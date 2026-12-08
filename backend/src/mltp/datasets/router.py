import shutil
import uuid
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query, Request

from mltp.core.errors import ApiError
from mltp.datasets.encoding import CHOICES
from mltp.datasets.schemas import DatasetDetail, DatasetList, UploadOut
from mltp.datasets.service import DatasetService
from mltp.datasets.upload import (
    UploadError,
    clean_filename,
    dataset_name,
    is_csv_name,
    save_stream,
)
from mltp.jobs.router import get_job_service
from mltp.jobs.service import JobService
from mltp.settings import Settings

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def get_dataset_service(request: Request) -> DatasetService:
    return cast(DatasetService, request.app.state.dataset_service)


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


Datasets = Annotated[DatasetService, Depends(get_dataset_service)]
Jobs = Annotated[JobService, Depends(get_job_service)]
Config = Annotated[Settings, Depends(get_app_settings)]


@router.post("/upload", response_model=UploadOut, status_code=202)
async def upload_csv(
    request: Request,
    datasets: Datasets,
    jobs: Jobs,
    settings: Config,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
    encoding: Annotated[str, Query()] = "auto",
) -> UploadOut:
    """Receive a CSV as the raw request body and queue its import.

    The body is written to disk in pieces, so a file of any size costs about 1 MB of memory.
    The browser sends ``fetch(url, {method: "POST", body: file})`` with the file as the body.
    """
    if encoding not in CHOICES:
        raise ApiError(422, "dataset.invalid_encoding", {"allowed": list(CHOICES)})
    name = clean_filename(filename)
    if not name or not is_csv_name(name):
        raise ApiError(415, "dataset.unsupported_type", {"allowed": [".csv"]})

    limit = settings.max_upload_bytes
    declared = request.headers.get("content-length")
    if declared and declared.isdigit():
        size = int(declared)
        if size > limit:
            raise ApiError(413, "dataset.too_large", {"limit_bytes": limit})
        # The upload, then its converted copy, both live on disk for a while.
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(settings.data_dir).free
        if size * 2 > free:
            raise ApiError(
                507, "dataset.insufficient_disk", {"needed_bytes": size * 2, "free_bytes": free}
            )

    raw = settings.uploads_dir / f"{uuid.uuid4().hex}.csv"
    try:
        received = await save_stream(request.stream(), raw, limit)
    except UploadError as error:
        raise ApiError(error.status_code, error.code, error.params) from error

    dataset_id, version_id = datasets.create_upload(
        name=dataset_name(name),
        original_filename=name,
        source_bytes=received,
        raw_path=str(raw),
        encoding_choice=encoding,
    )
    try:
        job_id = jobs.enqueue("ingest_csv", {"version_id": version_id})
    except Exception:
        datasets.mark_failed(version_id, "dataset.ingest_failed", "could not queue the import")
        raw.unlink(missing_ok=True)
        raise
    datasets.attach_job(version_id, job_id)
    return UploadOut(dataset_id=dataset_id, version_id=version_id, job_id=job_id)


@router.get("", response_model=DatasetList)
def list_datasets(
    datasets: Datasets,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DatasetList:
    items, total = datasets.list_datasets(limit, offset)
    return DatasetList.model_validate({"items": items, "total": total})


@router.get("/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: int, datasets: Datasets) -> DatasetDetail:
    record = datasets.get_dataset(dataset_id)
    if record is None:
        raise ApiError(404, "dataset.not_found", {"id": dataset_id})
    return DatasetDetail.model_validate(record)
