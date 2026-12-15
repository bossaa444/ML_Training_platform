"""The ``batch_predict_images`` job: score every image of a dataset version with an image model.

The Manifest is read ``predict_image_chunk_rows`` images at a time. Each chunk is decoded, scored
as one torch batch and written as a small Parquet file; at the end the parts are joined into the
one file the user downloads, as CSV or Parquet. An image that cannot be read gives a row with no
prediction and ``error = 'image.unreadable'``; the job goes on.
"""

import shutil
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel

from mltp.core.memory import peak_rss_bytes
from mltp.datasets.query import connect, literal, quote
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobContext, JobFailure
from mltp.serving.job import output_path
from mltp.serving.predict import open_image_model, unused_name
from mltp.training.errors import TrainError
from mltp.training.service import TrainingService
from mltp.vision.images import ImageSkip
from mltp.vision.predict import (
    bundle_transform,
    pick_predict_device,
    predict_probabilities,
    read_rgb,
)

UNREADABLE = "image.unreadable"

Format = Literal["csv", "parquet"]


class PredictImagesParams(BaseModel):
    run_id: int
    dataset_id: int
    version: int
    format: Format = "csv"


def _write_part(con: Any, frame: pd.DataFrame, path: Path, sql_types: dict[str, str]) -> None:
    """Write one chunk with fixed column types, so parts with only errors still merge."""
    select = ", ".join(f"CAST({quote(c)} AS {t}) AS {quote(c)}" for c, t in sql_types.items())
    con.register("scored", frame)
    try:
        con.execute(
            f"COPY (SELECT {select} FROM scored) "  # noqa: S608
            f"TO {literal(path)} (FORMAT parquet, COMPRESSION zstd)"
        )
    finally:
        con.unregister("scored")


def run_predict_images(ctx: JobContext, params: PredictImagesParams) -> dict[str, Any]:
    settings = ctx.settings
    try:
        bundle = open_image_model(settings, TrainingService(ctx.engine), params.run_id)
    except TrainError as error:
        raise JobFailure(error.code, error.detail or None) from error

    datasets = DatasetService(ctx.engine)
    record = datasets.get_dataset(params.dataset_id)
    if record is None or record.get("kind") != "image":
        raise JobFailure("training.model_not_for_dataset", f"dataset {params.dataset_id}")
    version = datasets.find_version(params.dataset_id, params.version)
    if version is None or version["status"] != "ready" or not version["parquet_path"]:
        raise JobFailure("dataset.not_ready", f"dataset {params.dataset_id}")
    manifest = Path(version["parquet_path"])
    images_dir = manifest.parent / "images"

    chunk_rows = settings.predict_image_chunk_rows
    final = output_path(settings.predictions_dir, ctx.job_id, params.format)
    work = settings.tmp_dir / f"predict-{ctx.job_id}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    settings.predictions_dir.mkdir(parents=True, exist_ok=True)

    device = pick_predict_device(settings)
    transform = bundle_transform(bundle)
    reader = connect(settings.duckdb_memory_limit, settings.duckdb_threads or 2, settings.tmp_dir)
    writer = connect("512MB", 1, settings.tmp_dir)
    parts: list[Path] = []
    done = errors = 0
    try:
        source = literal(manifest)
        total, labeled = reader.execute(
            f"SELECT count(*), count(label) FROM read_parquet({source})"  # noqa: S608
        ).fetchone() or (0, 0)
        if not total:
            raise JobFailure("training.no_rows")
        has_label = bool(labeled)

        taken = {"path", "label"} if has_label else {"path"}
        names: dict[str, str] = {}
        for key, wanted in (("prediction", "prediction"), ("probability", "probability")):
            names[key] = unused_name(wanted, taken)
            taken.add(names[key])
        proba_names = []
        for label in bundle.classes:
            proba_names.append(unused_name(f"probability_{label}", taken))
            taken.add(proba_names[-1])
        error_name = unused_name("error", taken)

        sql_types = {"path": "VARCHAR"}
        if has_label:
            sql_types["label"] = "VARCHAR"
        sql_types[names["prediction"]] = "VARCHAR"
        sql_types[names["probability"]] = "DOUBLE"
        sql_types.update({n: "DOUBLE" for n in proba_names})
        sql_types[error_name] = "VARCHAR"

        ctx.log(
            f"predicting {total:,} images with run {params.run_id} on {device}, "
            f"{chunk_rows:,} at a time"
        )
        cursor = reader.execute(f"SELECT path, label FROM read_parquet({source})")  # noqa: S608
        while True:
            rows = cursor.fetchmany(chunk_rows)
            if not rows:
                break
            tensors: list[Any] = []
            good: list[int] = []
            for index, (path, _label) in enumerate(rows):
                try:
                    image = read_rgb(images_dir / str(path), settings.image_max_pixels)
                except ImageSkip:
                    continue
                tensors.append(transform(image))
                good.append(index)
            scored: list[list[float]] = []
            if tensors:
                import torch

                scored = predict_probabilities(bundle, torch.stack(tensors), device)
            by_index = dict(zip(good, scored, strict=True))

            data: dict[str, list[Any]] = {"path": [r[0] for r in rows]}
            if has_label:
                data["label"] = [r[1] for r in rows]
            predictions: list[Any] = []
            best: list[Any] = []
            for index in range(len(rows)):
                probabilities = by_index.get(index)
                if probabilities is None:
                    predictions.append(None)
                    best.append(None)
                else:
                    top = max(range(len(probabilities)), key=probabilities.__getitem__)
                    predictions.append(bundle.classes[top])
                    best.append(probabilities[top])
            data[names["prediction"]] = predictions
            data[names["probability"]] = best
            for column, name in enumerate(proba_names):
                data[name] = [
                    None if (p := by_index.get(i)) is None else p[column] for i in range(len(rows))
                ]
            data[error_name] = [None if i in by_index else UNREADABLE for i in range(len(rows))]
            errors += len(rows) - len(by_index)

            part = work / f"part-{len(parts):06d}.parquet"
            _write_part(writer, pd.DataFrame(data), part, sql_types)
            parts.append(part)
            done += len(rows)
            ctx.progress(min(0.95, done / total * 0.95), "predict")

        ctx.progress(0.96, "write")
        files = "[" + ", ".join(literal(p) for p in parts) + "]"
        options = (
            "FORMAT csv, HEADER" if params.format == "csv" else "FORMAT parquet, COMPRESSION zstd"
        )
        writer.execute(
            f"COPY (SELECT * FROM read_parquet({files}, union_by_name=true)) "  # noqa: S608
            f"TO {literal(final)} ({options})"
        )
    except BaseException:
        final.unlink(missing_ok=True)  # a half-written result would only mislead
        raise
    finally:
        reader.close()
        writer.close()
        shutil.rmtree(work, ignore_errors=True)

    ctx.log(f"done: {done:,} images written, {errors:,} unreadable")
    return {
        "run_id": params.run_id,
        "dataset_id": params.dataset_id,
        "version": params.version,
        "format": params.format,
        "rows": done,
        "bytes": final.stat().st_size,
        "columns": list(sql_types),
        "prediction_column": names["prediction"],
        "errors": errors,
        "peak_memory_mb": round(peak / 1024**2) if (peak := peak_rss_bytes()) else None,
    }
