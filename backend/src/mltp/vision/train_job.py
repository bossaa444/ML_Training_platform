"""The ``train_image`` job: train the image model of one run and store what came out."""

import shutil
from pathlib import Path
from typing import Any

import duckdb
from pydantic import BaseModel

from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext, JobFailure
from mltp.training.errors import TrainError
from mltp.training.gpu import choose_device
from mltp.training.runner import RunCancelled, run_in_process
from mltp.training.service import TrainingService
from mltp.vision.catalog import image_model_def, load_image_defaults
from mltp.vision.runtime import require_torch
from mltp.vision.spec import MODEL_FILE, ImageSpec
from mltp.vision.weights import weights_path

CHILD_MODULE = "mltp.vision.child"


class ImageTrainParams(BaseModel):
    run_id: int


def read_classes(manifest_path: str) -> list[str]:
    """Sorted distinct labels of the Manifest; unlabeled images are ignored."""
    con = duckdb.connect()
    try:
        rows = con.execute(
            "SELECT DISTINCT label FROM read_parquet(?) WHERE label IS NOT NULL ORDER BY label",
            [manifest_path],
        ).fetchall()
    finally:
        con.close()
    return sorted(str(r[0]) for r in rows)


def run_train_image(ctx: JobContext, params: ImageTrainParams) -> dict[str, Any]:
    settings = ctx.settings
    service = TrainingService(ctx.engine)
    run = service.get_run(params.run_id)
    if run is None:
        raise JobFailure("training.run_not_found", str(params.run_id))

    try:
        require_torch()
    except TrainError as error:
        service.mark_failed(params.run_id, error.code, error.params, error.detail)
        raise JobFailure(error.code, error.detail or None) from error

    version = DatasetService(ctx.engine).find_version(run["dataset_id"], run["dataset_version"])
    if version is None or version["status"] != "ready" or not version["parquet_path"]:
        service.mark_failed(params.run_id, "dataset.not_ready")
        raise JobFailure("dataset.not_ready", f"dataset {run['dataset_id']}")
    classes = read_classes(version["parquet_path"])
    if len(classes) < 2:
        service.mark_failed(params.run_id, "training.dataset_unlabeled")
        raise JobFailure("training.dataset_unlabeled", f"dataset {run['dataset_id']}")

    model = image_model_def(run["model_id"])
    defaults = load_image_defaults(settings.models_config)
    pretrained = (
        weights_path(settings, run["model_id"])
        if run["params"].get("pretrained") and model.pretrained
        else None
    )
    out = settings.runs_dir / str(params.run_id)
    spec = ImageSpec(
        manifest_path=version["parquet_path"],
        images_dir=str(Path(version["parquet_path"]).parent / "images"),
        classes=classes,
        model_id=run["model_id"],
        params=run["params"],
        test_size=run["test_size"],
        validation_split=defaults["validation_split"],
        seed=run["seed"],
        device=choose_device(run["use_gpu"], True, settings.gpu),  # type: ignore[arg-type]
        workers=settings.image_workers,
        out_dir=str(out),
        pretrained_path=None if pretrained is None else str(pretrained),
    )

    service.mark_running(params.run_id)
    ctx.log(f"training {spec.model_id} (image_classification) on {spec.device}")
    ctx.report(0.01, "load")
    try:
        result = run_in_process(
            spec,
            ctx.cancel_requested,
            lambda fraction, stage: ctx.report(fraction, stage),
            ctx.log,
            module=CHILD_MODULE,
        )
    except RunCancelled:
        shutil.rmtree(out, ignore_errors=True)
        service.mark_cancelled(params.run_id)
        raise JobCancelled from None
    except TrainError as error:
        (out / MODEL_FILE).unlink(missing_ok=True)
        service.mark_failed(params.run_id, error.code, error.params, error.detail)
        raise JobFailure(error.code, error.detail or None) from error

    service.mark_succeeded(params.run_id, result)
    metrics = result["metrics"]
    ctx.log(f"done: accuracy {metrics.get('accuracy')}")
    return {"run_id": params.run_id, "metrics": metrics}
