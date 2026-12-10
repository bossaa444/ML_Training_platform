import shutil
import uuid
from pathlib import Path
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Query, Request
from pydantic import TypeAdapter, ValidationError

from mltp.auth.deps import CurrentUser
from mltp.core.errors import ApiError
from mltp.datasets.encoding import CHOICES
from mltp.datasets.prepare import Preview, preview_recipe, validate_recipe
from mltp.datasets.query import MAX_PAGE, Filter, QueryError, fetch_page
from mltp.datasets.schemas import (
    DatasetDetail,
    DatasetList,
    PreviewIn,
    ProfileOut,
    RecipeOut,
    RowsOut,
    SavedOut,
    SaveIn,
    UploadOut,
)
from mltp.datasets.service import DatasetService
from mltp.datasets.tables import READY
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
    who: CurrentUser,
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
        created_by=who,
    )
    try:
        job_id = jobs.enqueue("ingest_csv", {"version_id": version_id}, created_by=who)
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


@router.get("/recipes", response_model=list[RecipeOut])
def list_recipes(datasets: Datasets, limit: Annotated[int, Query(ge=1, le=200)] = 100) -> Any:
    """Recipes that made a version, so one can be copied onto another dataset."""
    return datasets.list_recipes(limit)


def _ready_version(datasets: DatasetService, dataset_id: int, version: int) -> dict[str, Any]:
    record = datasets.find_version(dataset_id, version)
    if record is None:
        raise ApiError(404, "dataset.version_not_found", {"id": dataset_id, "version": version})
    if record["status"] != READY or not record["parquet_path"] or not record["columns"]:
        raise ApiError(409, "dataset.not_ready", {"id": dataset_id, "version": version})
    return record


@router.get("/{dataset_id}/versions/{version}/rows", response_model=RowsOut)
def get_rows(
    dataset_id: int,
    version: int,
    datasets: Datasets,
    settings: Config,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 100,
    sort: Annotated[str | None, Query(max_length=512)] = None,
    desc: bool = False,
    filters: Annotated[str | None, Query(max_length=20000, description="JSON list")] = None,
) -> RowsOut:
    """A page of rows, optionally sorted and filtered. Filters are a JSON list of
    ``{column, op, value}``; they are checked against the dataset's columns and sent to the
    database as parameters."""
    record = _ready_version(datasets, dataset_id, version)
    try:
        parsed = TypeAdapter(list[Filter]).validate_json(filters) if filters else []
    except ValidationError as error:
        raise ApiError(422, "dataset.filter_invalid", {"reason": "malformed"}) from error
    try:
        page = fetch_page(
            Path(record["parquet_path"]),
            record["columns"],
            offset=offset,
            limit=limit,
            sort=sort,
            descending=desc,
            filters=parsed,
            known_total=record["rows"],
            memory_limit=settings.duckdb_memory_limit,
            threads=settings.duckdb_threads,
            tmp_dir=settings.tmp_dir,
        )
    except QueryError as error:
        status = 504 if error.code == "dataset.query_timeout" else 422
        raise ApiError(status, error.code, error.params) from error
    return RowsOut(columns=page.columns, rows=page.rows, total=page.total)


@router.get("/{dataset_id}/versions/{version}/profile", response_model=ProfileOut)
def get_profile(dataset_id: int, version: int, datasets: Datasets) -> ProfileOut:
    state = datasets.get_profile(dataset_id, version)
    if state is None:
        raise ApiError(404, "dataset.version_not_found", {"id": dataset_id, "version": version})
    return ProfileOut.model_validate(state)


@router.post("/{dataset_id}/versions/{version}/profile", response_model=ProfileOut, status_code=202)
def run_profile_again(
    dataset_id: int, version: int, datasets: Datasets, jobs: Jobs, who: CurrentUser
) -> ProfileOut:
    """Start the profile again, for a version whose profile failed or was never queued."""
    record = _ready_version(datasets, dataset_id, version)
    state = datasets.get_profile(dataset_id, version)
    if state is not None and state["status"] in ("processing", "ready"):
        return ProfileOut.model_validate(state)
    job_id = jobs.enqueue("profile_dataset", {"version_id": record["id"]}, created_by=who)
    datasets.attach_profile_job(record["id"], job_id)
    state = datasets.get_profile(dataset_id, version)
    return ProfileOut.model_validate(state)


@router.post("/{dataset_id}/versions/{version}/prepare/preview", response_model=Preview)
def preview_prepare(
    dataset_id: int, version: int, body: PreviewIn, datasets: Datasets, settings: Config
) -> Preview:
    """The first rows after the first ``upto`` steps, and the first step that does not work."""
    record = _ready_version(datasets, dataset_id, version)
    return preview_recipe(
        Path(record["parquet_path"]),
        record["columns"],
        body.recipe,
        upto=body.upto,
        memory_limit=settings.duckdb_memory_limit,
        threads=settings.duckdb_threads,
        tmp_dir=settings.tmp_dir,
    )


@router.post("/{dataset_id}/versions/{version}/prepare", response_model=SavedOut, status_code=202)
def save_prepare(
    dataset_id: int,
    version: int,
    body: SaveIn,
    datasets: Datasets,
    jobs: Jobs,
    settings: Config,
    who: CurrentUser,
) -> SavedOut:
    """Apply the recipe in the background and keep the result as a new version. The version it
    starts from is not changed."""
    record = _ready_version(datasets, dataset_id, version)
    problem = validate_recipe(
        Path(record["parquet_path"]), record["columns"], body.recipe, settings.tmp_dir
    )
    if problem is not None:
        raise ApiError(
            422,
            "recipe.invalid",
            {"step": problem.step, "reason": problem.reason, "detail": problem.detail},
        )
    version_id, number = datasets.create_derived(
        dataset_id, record, body.recipe.model_dump(mode="json")
    )
    try:
        job_id = jobs.enqueue("apply_recipe", {"version_id": version_id}, created_by=who)
    except Exception:
        datasets.mark_failed(version_id, "dataset.ingest_failed", "could not queue the job")
        raise
    datasets.attach_job(version_id, job_id)
    return SavedOut(dataset_id=dataset_id, version_id=version_id, version=number, job_id=job_id)


@router.get("/{dataset_id}", response_model=DatasetDetail)
def get_dataset(dataset_id: int, datasets: Datasets) -> DatasetDetail:
    record = datasets.get_dataset(dataset_id)
    if record is None:
        raise ApiError(404, "dataset.not_found", {"id": dataset_id})
    return DatasetDetail.model_validate(record)
