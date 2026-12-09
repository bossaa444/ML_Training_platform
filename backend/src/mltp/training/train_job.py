"""The ``train_model`` job: train the model of one run and store what came out."""

import os
import shutil
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext, JobFailure
from mltp.training.catalog import model_def
from mltp.training.errors import TrainError
from mltp.training.gpu import choose_device
from mltp.training.runner import RunCancelled, run_in_process
from mltp.training.service import TrainingService
from mltp.training.spec import MODEL_FILE, TrainSpec


class TrainParams(BaseModel):
    run_id: int


def run_dir(runs_dir: Path, run_id: int) -> Path:
    return runs_dir / str(run_id)


def run_train(ctx: JobContext, params: TrainParams) -> dict[str, Any]:
    settings = ctx.settings
    service = TrainingService(ctx.engine)
    run = service.get_run(params.run_id)
    if run is None:
        raise JobFailure("training.run_not_found", str(params.run_id))

    version = DatasetService(ctx.engine).find_version(run["dataset_id"], run["dataset_version"])
    if version is None or version["status"] != "ready" or not version["parquet_path"]:
        service.mark_failed(params.run_id, "dataset.not_ready")
        raise JobFailure("dataset.not_ready", f"dataset {run['dataset_id']}")

    model = model_def(run["model_id"], run["task"])
    out = run_dir(settings.runs_dir, params.run_id)
    spec = TrainSpec(
        parquet_path=version["parquet_path"],
        columns=version["columns"],
        total_rows=int(version["rows"] or 0),
        target=run["target"],
        features=run["features"],
        task=run["task"],
        model_id=run["model_id"],
        params=run["params"],
        test_size=run["test_size"],
        seed=run["seed"],
        memory_budget_bytes=settings.train_memory_budget_mb * 1024**2,
        device=choose_device(run["use_gpu"], model.gpu, settings.gpu),  # type: ignore[arg-type]
        n_jobs=settings.train_threads or os.cpu_count() or 1,
        out_dir=str(out),
    )

    service.mark_running(params.run_id)
    ctx.log(f"training {spec.model_id} ({spec.task}) on {spec.device}")
    ctx.report(0.01, "load")
    try:
        result = run_in_process(
            spec,
            ctx.cancel_requested,
            lambda fraction, stage: ctx.report(fraction, stage),
            ctx.log,
        )
    except RunCancelled:
        shutil.rmtree(out, ignore_errors=True)
        service.mark_cancelled(params.run_id)
        raise JobCancelled from None
    except TrainError as error:
        # nothing worth keeping: a half-written model file would only mislead
        (out / MODEL_FILE).unlink(missing_ok=True)
        service.mark_failed(params.run_id, error.code, error.params, error.detail)
        raise JobFailure(error.code, error.detail or None) from error

    service.mark_succeeded(params.run_id, result)
    metrics = result["metrics"]
    headline = metrics.get("accuracy", metrics.get("r2"))
    ctx.log(f"done: score {headline}")
    return {"run_id": params.run_id, "metrics": metrics}
