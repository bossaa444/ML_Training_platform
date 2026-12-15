"""The ``batch_predict`` job: score every row of a dataset version with a trained model.

The table is read, scored and written ``predict_chunk_rows`` rows at a time, so a table of any
size needs about the memory of one chunk. Each scored chunk is written as a small Parquet file; at
the end they are joined into the one file the user downloads, as CSV or Parquet.
"""

import shutil
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel

from mltp.core.memory import peak_rss_bytes
from mltp.datasets.query import connect, literal
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobContext, JobFailure
from mltp.serving.predict import open_table_model, unused_name
from mltp.training.errors import TrainError
from mltp.training.service import TrainingService

VECTOR = 2048  # rows DuckDB hands over at a time

Format = Literal["csv", "parquet"]


class PredictParams(BaseModel):
    run_id: int
    dataset_id: int
    version: int
    format: Format = "csv"
    probabilities: bool = False


def output_path(predictions_dir: Path, job_id: int, fmt: str) -> Path:
    return predictions_dir / f"{job_id}.{fmt}"


def run_predict(ctx: JobContext, params: PredictParams) -> dict[str, Any]:
    settings = ctx.settings
    try:
        bundle = open_table_model(settings, TrainingService(ctx.engine), params.run_id)
    except TrainError as error:
        raise JobFailure(error.code, error.detail or None) from error

    version = DatasetService(ctx.engine).find_version(params.dataset_id, params.version)
    if version is None or version["status"] != "ready" or not version["parquet_path"]:
        raise JobFailure("dataset.not_ready", f"dataset {params.dataset_id}")
    names = [c["name"] for c in version["columns"]]
    missing = [f["name"] for f in bundle.features if f["name"] not in names]
    if missing:
        raise JobFailure("training.missing_columns", ", ".join(missing))
    if params.probabilities and bundle.classes is None:
        raise JobFailure("training.no_probabilities")

    total = int(version["rows"] or 0)
    chunk_rows = settings.predict_chunk_rows
    final = output_path(settings.predictions_dir, ctx.job_id, params.format)
    work = settings.tmp_dir / f"predict-{ctx.job_id}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    settings.predictions_dir.mkdir(parents=True, exist_ok=True)

    taken = set(names)
    label_name = unused_name("prediction", taken)
    taken.add(label_name)
    proba_names: list[str] = []
    for label in bundle.classes or []:
        if params.probabilities:
            proba_names.append(unused_name(f"probability_{label}", taken))
            taken.add(proba_names[-1])

    ctx.log(f"predicting {total:,} rows with run {params.run_id}, {chunk_rows:,} rows at a time")
    reader = connect(settings.duckdb_memory_limit, settings.duckdb_threads or 2, settings.tmp_dir)
    writer = connect("512MB", 1, settings.tmp_dir)
    parts: list[Path] = []
    done = 0
    try:
        source = literal(Path(version["parquet_path"]))
        cursor = reader.execute(f"SELECT * FROM read_parquet({source})")  # noqa: S608
        while True:
            chunk = cursor.fetch_df_chunk(max(1, chunk_rows // VECTOR))
            if chunk is None or len(chunk) == 0:
                break
            labels = bundle.predict(chunk)
            out = chunk.copy()
            out[label_name] = labels
            if proba_names:
                probabilities = bundle.predict_proba(chunk)
                for index, column in enumerate(proba_names):
                    out[column] = probabilities[:, index]
            part = work / f"part-{len(parts):06d}.parquet"
            _write_part(writer, out, part)
            parts.append(part)
            done += len(chunk)
            ctx.progress(min(0.95, done / total * 0.95) if total else 0.5, "predict")
        if not parts:
            raise JobFailure("training.no_rows")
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

    columns = [*names, label_name, *proba_names]
    ctx.log(f"done: {done:,} rows written")
    return {
        "run_id": params.run_id,
        "dataset_id": params.dataset_id,
        "version": params.version,
        "format": params.format,
        "rows": done,
        "bytes": final.stat().st_size,
        "columns": columns,
        "prediction_column": label_name,
        "peak_memory_mb": round(peak / 1024**2) if (peak := peak_rss_bytes()) else None,
    }


def _write_part(con: Any, frame: pd.DataFrame, path: Path) -> None:
    con.register("scored", frame)
    try:
        con.execute(f"COPY scored TO {literal(path)} (FORMAT parquet, COMPRESSION zstd)")  # noqa: S608
    finally:
        con.unregister("scored")
