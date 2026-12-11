from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Query, Request
from pydantic import ValidationError

from mltp.access.guard import Guarded
from mltp.access.policy import Action
from mltp.access.principal import CurrentPrincipal
from mltp.auth.deps import CurrentUser
from mltp.connectors import rest, sql
from mltp.connectors.crypto import SecretError
from mltp.connectors.errors import ConnectorError
from mltp.connectors.fetch import preview_frame
from mltp.connectors.files import TABLE_SUFFIXES, list_files, resolve_inside
from mltp.connectors.schemas import (
    ConnectorIn,
    ConnectorList,
    ConnectorOut,
    DatabaseSecret,
    FetchCreated,
    FilesConfig,
    PreviewOut,
    RestSecret,
    ServerFile,
)
from mltp.connectors.service import ConnectorService
from mltp.core.errors import ApiError
from mltp.datasets.query import CELL_LIMIT
from mltp.datasets.service import DatasetService
from mltp.jobs.router import get_job_service
from mltp.jobs.service import JobService
from mltp.settings import Settings
from mltp.training.router import get_app_settings, get_datasets

router = APIRouter(prefix="/api/connectors", tags=["connectors"])


def get_connectors(request: Request) -> ConnectorService:
    return cast(ConnectorService, request.app.state.connector_service)


Connectors = Annotated[ConnectorService, Depends(get_connectors)]
Datasets = Annotated[DatasetService, Depends(get_datasets)]
Jobs = Annotated[JobService, Depends(get_job_service)]
Config = Annotated[Settings, Depends(get_app_settings)]


def _refuse(error: ConnectorError | SecretError) -> ApiError:
    params = error.params if isinstance(error, ConnectorError) else {}
    return ApiError(422, error.code, params)


def _validate(body: ConnectorIn, settings: Settings) -> tuple[dict[str, Any], dict[str, Any]]:
    """The config and the secret of a new connector, checked, with nothing run yet."""
    try:
        if body.kind == "database":
            db = sql.DatabaseConfig.model_validate(body.config)
            secret = DatabaseSecret.model_validate(body.secret)
            sql.check_config(db, settings.files_roots)
            return db.model_dump(exclude_none=True), secret.model_dump(exclude_none=True)
        if body.kind == "rest_api":
            api = rest.RestConfig.model_validate(body.config)
            keys = RestSecret.model_validate(body.secret)
            rest.check_url(api.url)
            return api.model_dump(exclude_none=True), keys.model_dump()
        files = FilesConfig.model_validate(body.config)
        resolve_inside(settings.files_roots, files.root, files.path, TABLE_SUFFIXES)
        return files.model_dump(exclude_none=True), {}
    except ValidationError as error:
        raise ApiError(
            422,
            "connector.invalid",
            {"errors": error.errors(include_url=False, include_context=False, include_input=False)},
        ) from error
    except ConnectorError as error:
        raise _refuse(error) from error


@router.post("", response_model=ConnectorOut, status_code=201)
def create_connector(
    body: ConnectorIn, connectors: Connectors, settings: Config, who: CurrentUser, guard: Guarded
) -> ConnectorOut:
    if body.project_id is None:
        raise ApiError(422, "project.required")
    guard.project(body.project_id, Action.EDIT)
    config, secret = _validate(body, settings)
    try:
        connector_id = connectors.create(
            name=body.name.strip(),
            kind=body.kind,
            config=config,
            secret=secret,
            project_id=body.project_id,
            created_by=who,
        )
    except SecretError as error:
        raise _refuse(error) from error
    return ConnectorOut.model_validate(connectors.get(connector_id))


@router.get("", response_model=ConnectorList)
def list_connectors(
    connectors: Connectors,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    project_id: Annotated[int | None, Query()] = None,
) -> ConnectorList:
    try:
        items, total = connectors.list(limit, offset, principal.visible(project_id))
    except SecretError as error:
        raise _refuse(error) from error
    return ConnectorList(items=[ConnectorOut.model_validate(i) for i in items], total=total)


@router.get("/server-files", response_model=list[ServerFile])
def server_files(settings: Config, principal: CurrentPrincipal) -> list[ServerFile]:
    """The files in the folders the administrator allows, so one can be picked by name."""
    if not principal.can_edit_somewhere():
        raise ApiError(403, "auth.forbidden")
    return [ServerFile.model_validate(f) for f in list_files(settings.files_roots)]


@router.get("/{connector_id}", response_model=ConnectorOut)
def get_connector(connector_id: int, connectors: Connectors, guard: Guarded) -> ConnectorOut:
    guard.connector(connector_id, Action.READ)
    try:
        record = connectors.get(connector_id)
    except SecretError as error:
        raise _refuse(error) from error
    if record is None:
        raise ApiError(404, "connector.not_found", {"id": connector_id})
    return ConnectorOut.model_validate(record)


@router.delete("/{connector_id}", status_code=204)
def delete_connector(connector_id: int, connectors: Connectors, guard: Guarded) -> None:
    """Forget the connector. Datasets it made stay."""
    guard.connector(connector_id, Action.EDIT)
    if not connectors.delete(connector_id):
        raise ApiError(404, "connector.not_found", {"id": connector_id})


@router.post("/{connector_id}/test", response_model=PreviewOut)
def test_connector(
    connector_id: int, connectors: Connectors, settings: Config, guard: Guarded
) -> PreviewOut:
    """Connect, run the query or read the first page, and show the first rows."""
    guard.connector(connector_id, Action.EDIT)
    try:
        found = connectors.get_internal(connector_id)
    except SecretError as error:
        raise _refuse(error) from error
    if found is None:
        raise ApiError(404, "connector.not_found", {"id": connector_id})
    record, secret = found
    try:
        frame = preview_frame(record["kind"], record["config"], secret, settings)
    except ConnectorError as error:
        raise _refuse(error) from error
    except Exception as error:
        # a driver's message can hold the address and the password: only the kind of error goes out
        raise ApiError(
            422, "connector.connection_failed", {"reason": type(error).__name__}
        ) from error
    return PreviewOut(
        columns=[str(c) for c in frame.columns],
        rows=[[_cell(v) for v in row] for row in frame.itertuples(index=False)],
    )


@router.post("/{connector_id}/fetch", response_model=FetchCreated, status_code=202)
def fetch_connector(
    connector_id: int,
    connectors: Connectors,
    datasets: Datasets,
    jobs: Jobs,
    who: CurrentUser,
    guard: Guarded,
) -> FetchCreated:
    """Fetch the data into a dataset. The first time makes the dataset; later ones add a version."""
    project_id = guard.connector(connector_id, Action.EDIT)
    try:
        record = connectors.get(connector_id)
    except SecretError as error:
        raise _refuse(error) from error
    if record is None:
        raise ApiError(404, "connector.not_found", {"id": connector_id})
    dataset_id, version_id, number = datasets.create_import(
        dataset_id=record["dataset_id"],
        name=record["name"],
        label=record["name"],
        project_id=project_id,
        created_by=who,
    )
    if record["dataset_id"] is None:
        connectors.attach_dataset(connector_id, dataset_id)
    try:
        job_id = jobs.enqueue(
            "fetch_connector",
            {"connector_id": connector_id, "version_id": version_id},
            created_by=who,
            project_id=project_id,
        )
    except Exception:
        datasets.mark_failed(version_id, "connector.fetch_failed", "could not queue the job")
        raise
    datasets.attach_job(version_id, job_id)
    return FetchCreated(job_id=job_id, dataset_id=dataset_id, version=number)


def _cell(value: Any) -> Any:
    """A value that survives as JSON, and not too long."""
    if value is None or isinstance(value, bool | int | float):
        return None if value != value else value  # NaN is not JSON
    return str(value)[:CELL_LIMIT]
