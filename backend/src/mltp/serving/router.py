from typing import TYPE_CHECKING, Annotated, Any, cast

import pandas as pd
from fastapi import APIRouter, Depends, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from mltp.access.guard import Guarded
from mltp.access.policy import Action
from mltp.auth.deps import CurrentUser
from mltp.core.errors import ApiError
from mltp.datasets.service import DatasetService
from mltp.jobs.router import get_job_service
from mltp.jobs.service import JobService
from mltp.serving.job import output_path
from mltp.serving.predict import (
    ModelCache,
    kind_of_task,
    model_path,
    open_image_model,
    open_model,
    open_table_model,
    predict_rows,
)
from mltp.serving.schemas import (
    BatchCreated,
    BatchIn,
    FeatureOut,
    ModelOut,
    ModelRef,
    PredictImageOut,
    PredictIn,
    PredictOut,
    TopOut,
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
from mltp.vision.images import ImageSkip
from mltp.vision.predict import DEFAULT_TOP_K, MAX_TOP_K, predict_image

if TYPE_CHECKING:  # torch is optional, so the image bundle is only named for the type checker
    from mltp.vision.bundle import ImageBundle

router = APIRouter(prefix="/api", tags=["serving"])

STATUS = {
    "training.run_not_found": 404,
    "training.model_unavailable": 409,
    "training.model_corrupt": 409,
    "training.wrong_model_kind": 409,
}
PREDICTION_JOBS = ("batch_predict", "batch_predict_images")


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
) -> "ModelBundle | ImageBundle":
    try:
        return open_model(settings, training, run_id, cache)
    except TrainError as error:
        raise _refuse(error) from error


def _table_model(
    settings: Settings, training: TrainingService, cache: ModelCache, run_id: int
) -> ModelBundle:
    try:
        return open_table_model(settings, training, run_id, cache)
    except TrainError as error:
        raise _refuse(error) from error


def _image_model(
    settings: Settings, training: TrainingService, cache: ModelCache, run_id: int
) -> "ImageBundle":
    try:
        return open_image_model(settings, training, run_id, cache)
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
    path = model_path(settings, run_id, run["task"])
    if kind_of_task(run["task"]) == "image":
        bundle = cast("ImageBundle", bundle)
        return ModelOut(
            run_id=run_id,
            model_id=run["model_id"],
            task="image_classification",
            target=run["target"],
            features=[],
            classes=bundle.classes,
            bytes=path.stat().st_size,
            sha256=run["model_sha256"],
            kind="image",
            img_size=bundle.img_size,
        )
    bundle = cast(ModelBundle, bundle)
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
    bundle = _table_model(settings, training, cache, run_id)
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


async def _read_limited(request: Request, limit: int) -> bytes:
    """The request body, refused with 413 as soon as it passes ``limit`` bytes."""
    size = 0
    chunks: list[bytes] = []
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise ApiError(413, "image.too_large", {"max_bytes": limit})
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/models/{run_id}/predict-image", response_model=PredictImageOut)
async def predict_image_endpoint(
    run_id: int,
    request: Request,
    training: Training,
    settings: Config,
    cache: Cache,
    guard: Guarded,
    top_k: Annotated[int, Query(ge=1, le=MAX_TOP_K)] = DEFAULT_TOP_K,
) -> PredictImageOut:
    """Classify one image sent as the raw request body. Runs on the CPU."""
    guard.run(run_id, Action.READ)
    limit = settings.predict_image_max_bytes
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise ApiError(413, "image.too_large", {"max_bytes": limit})
    bundle = await run_in_threadpool(_image_model, settings, training, cache, run_id)
    data = await _read_limited(request, limit)
    if not data:
        raise ApiError(422, "image.unreadable", {"reason": "empty"})
    try:
        top = await run_in_threadpool(predict_image, bundle, data, top_k, settings.image_max_pixels)
    except ImageSkip as skip:
        raise ApiError(422, "image.unreadable", {"reason": skip.reason}) from skip
    run = training.get_internal(run_id) or {}
    return PredictImageOut(
        top=[TopOut(label=label, probability=round(p, 6)) for label, p in top],
        classes=len(bundle.classes),
        model=ModelRef(run_id=run_id, model_id=run.get("model_id", "")),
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
    record = datasets.get_dataset(body.dataset_id)
    dataset_kind = "image" if record is not None and record.get("kind") == "image" else "table"
    run = training.get_internal(run_id) or {}
    model_kind = kind_of_task(run.get("task"))
    if dataset_kind != model_kind:
        raise ApiError(
            409,
            "training.model_not_for_dataset",
            {"model": run.get("model_id"), "kind": dataset_kind},
        )
    if model_kind == "image":
        job_id = jobs.enqueue(
            "batch_predict_images",
            {
                "run_id": run_id,
                "dataset_id": body.dataset_id,
                "version": version["version"],
                "format": body.format,
            },
            created_by=who,
            project_id=jobs.project_of_dataset(body.dataset_id),
        )
        return BatchCreated(job_id=job_id, dataset_id=body.dataset_id, version=version["version"])
    table = cast(ModelBundle, bundle)
    have = {c["name"] for c in version["columns"]}
    missing = [f["name"] for f in table.features if f["name"] not in have]
    if missing:
        raise ApiError(422, "training.missing_columns", {"columns": missing})
    if body.probabilities and table.classes is None:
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
    path = model_path(settings, run_id, run["task"])
    if run["status"] != "succeeded" or not run["model_sha256"] or not path.is_file():
        raise ApiError(409, "training.model_unavailable", {"id": run_id})
    if file_sha256(path) != run["model_sha256"]:
        raise ApiError(409, "training.model_corrupt", {"id": run_id})
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=f"run-{run_id}-{run['model_id']}{path.suffix}",
        headers={"X-Model-SHA256": run["model_sha256"]},
    )


@router.get("/predictions/{job_id}/download")
def download_predictions(job_id: int, jobs: Jobs, settings: Config, guard: Guarded) -> FileResponse:
    """The table a finished ``batch_predict`` or ``batch_predict_images`` job wrote."""
    guard.job(job_id, Action.READ)
    job: dict[str, Any] | None = jobs.get(job_id)
    if job is None or job["type"] not in PREDICTION_JOBS:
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
