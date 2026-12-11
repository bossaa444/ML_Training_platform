from typing import Annotated, Any, cast

import pandas as pd
from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse

from mltp.access.guard import Guarded
from mltp.access.policy import Action
from mltp.auth.deps import CurrentUser
from mltp.core.errors import ApiError
from mltp.datasets.service import DatasetService
from mltp.jobs.router import get_job_service
from mltp.jobs.service import JobService
from mltp.serving.job import output_path
from mltp.serving.predict import ModelCache, model_path, open_model, predict_rows
from mltp.serving.schemas import (
    BatchCreated,
    BatchIn,
    FeatureOut,
    ModelOut,
    PredictIn,
    PredictOut,
)
from mltp.settings import Settings
from mltp.training.bundle import ModelBundle, file_sha256
from mltp.training.errors import TrainError
from mltp.training.router import (
    _ready_version,
    get_app_settings,
    get_datasets,
    get_training_service,
)
from mltp.training.service import TrainingService

router = APIRouter(prefix="/api", tags=["serving"])

STATUS = {
    "training.run_not_found": 404,
    "training.model_unavailable": 409,
    "training.model_corrupt": 409,
}


def get_model_cache(request: Request) -> ModelCache:
    return cast(ModelCache, request.app.state.model_cache)


Training = Annotated[TrainingService, Depends(get_training_service)]
Datasets = Annotated[DatasetService, Depends(get_datasets)]
Jobs = Annotated[JobService, Depends(get_job_service)]
Config = Annotated[Settings, Depends(get_app_settings)]
Cache = Annotated[ModelCache, Depends(get_model_cache)]


def _refuse(error: TrainError) -> ApiError:
    return ApiError(STATUS.get(error.code, 422), error.code, error.params)


def _model(
    settings: Settings, training: TrainingService, cache: ModelCache, run_id: int
) -> ModelBundle:
    try:
        return open_model(settings, training, run_id, cache)
    except TrainError as error:
        raise _refuse(error) from error


@router.get("/models/{run_id}", response_model=ModelOut)
def get_model(
    run_id: int, training: Training, settings: Config, cache: Cache, guard: Guarded
) -> ModelOut:
    """What a model needs as input and what it gives back."""
    guard.run(run_id, Action.READ)
    bundle = _model(settings, training, cache, run_id)
    run = training.get_internal(run_id) or {}
    path = model_path(settings, run_id)
    return ModelOut(
        run_id=run_id,
        model_id=run["model_id"],
        task=bundle.task,  # type: ignore[arg-type]
        target=bundle.target,
        features=[FeatureOut(**f) for f in bundle.features],  # type: ignore[arg-type]
        classes=bundle.classes,
        bytes=path.stat().st_size,
        sha256=run["model_sha256"],
    )


@router.post("/models/{run_id}/predict", response_model=PredictOut)
def predict(
    run_id: int,
    body: PredictIn,
    training: Training,
    settings: Config,
    cache: Cache,
    guard: Guarded,
) -> PredictOut:
    """Score a few rows sent as JSON. Larger tables go through ``predict-batch``."""
    guard.run(run_id, Action.READ)
    if len(body.rows) > settings.predict_json_max_rows:
        raise ApiError(422, "training.too_many_rows", {"max": settings.predict_json_max_rows})
    bundle = _model(settings, training, cache, run_id)
    frame = pd.DataFrame(body.rows)
    try:
        labels, probabilities = predict_rows(bundle, frame, body.probabilities)
    except TrainError as error:
        raise _refuse(error) from error
    return PredictOut(
        run_id=run_id,
        task=bundle.task,  # type: ignore[arg-type]
        classes=bundle.classes,
        predictions=labels,
        probabilities=probabilities,
    )


@router.post("/models/{run_id}/predict-batch", response_model=BatchCreated, status_code=202)
def predict_batch(
    run_id: int,
    body: BatchIn,
    training: Training,
    datasets: Datasets,
    jobs: Jobs,
    settings: Config,
    cache: Cache,
    who: CurrentUser,
    guard: Guarded,
) -> BatchCreated:
    """Score a whole dataset version in the background and keep the result for download."""
    guard.run(run_id, Action.EDIT)
    bundle = _model(settings, training, cache, run_id)
    version = _ready_version(datasets, body.dataset_id, body.version)
    have = {c["name"] for c in version["columns"]}
    missing = [f["name"] for f in bundle.features if f["name"] not in have]
    if missing:
        raise ApiError(422, "training.missing_columns", {"columns": missing})
    if body.probabilities and bundle.classes is None:
        raise ApiError(422, "training.no_probabilities", {})
    job_id = jobs.enqueue(
        "batch_predict",
        {
            "run_id": run_id,
            "dataset_id": body.dataset_id,
            "version": version["version"],
            "format": body.format,
            "probabilities": body.probabilities,
        },
        created_by=who,
        project_id=jobs.project_of_dataset(body.dataset_id),
    )
    return BatchCreated(job_id=job_id, dataset_id=body.dataset_id, version=version["version"])


@router.get("/models/{run_id}/download")
def download_model(
    run_id: int, training: Training, settings: Config, guard: Guarded
) -> FileResponse:
    """The model file itself, for use outside this tool. Only a file that matches its
    fingerprint is sent."""
    guard.run(run_id, Action.READ)
    run = training.get_internal(run_id)
    if run is None:
        raise ApiError(404, "training.run_not_found", {"id": run_id})
    path = model_path(settings, run_id)
    if run["status"] != "succeeded" or not run["model_sha256"] or not path.is_file():
        raise ApiError(409, "training.model_unavailable", {"id": run_id})
    if file_sha256(path) != run["model_sha256"]:
        raise ApiError(409, "training.model_corrupt", {"id": run_id})
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=f"run-{run_id}-{run['model_id']}.joblib",
        headers={"X-Model-SHA256": run["model_sha256"]},
    )


@router.get("/predictions/{job_id}/download")
def download_predictions(job_id: int, jobs: Jobs, settings: Config, guard: Guarded) -> FileResponse:
    """The table a finished ``batch_predict`` job wrote."""
    guard.job(job_id, Action.READ)
    job: dict[str, Any] | None = jobs.get(job_id)
    if job is None or job["type"] != "batch_predict":
        raise ApiError(404, "job.not_found", {"id": job_id})
    result = job["result"] or {}
    if job["status"] != "succeeded" or "format" not in result:
        raise ApiError(409, "training.prediction_unavailable", {"id": job_id})
    path = output_path(settings.predictions_dir, job_id, result["format"])
    if not path.is_file():
        raise ApiError(409, "training.prediction_unavailable", {"id": job_id})
    media = "text/csv" if result["format"] == "csv" else "application/octet-stream"
    name = f"predictions-run{result['run_id']}-ds{result['dataset_id']}.{result['format']}"
    return FileResponse(path, media_type=media, filename=name)
