from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import Engine

from mltp.access.guard import Guarded
from mltp.access.policy import Action
from mltp.core.errors import ApiError
from mltp.housekeeping import service
from mltp.settings import Settings

router = APIRouter(prefix="/api", tags=["housekeeping"])


def _engine(request: Request) -> Engine:
    return cast(Engine, request.app.state.engine)


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


Db = Annotated[Engine, Depends(_engine)]
Config = Annotated[Settings, Depends(_settings)]


def _refuse(error: service.InUse | service.Missing) -> ApiError:
    if isinstance(error, service.Missing):
        return ApiError(404, error.code, {"id": error.key})
    return ApiError(409, error.code)


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: int, engine: Db, settings: Config, guard: Guarded) -> Response:
    """Remove a dataset with all its versions, and the experiments and models made from it."""
    guard.dataset(dataset_id, Action.EDIT)
    try:
        service.delete_dataset(engine, settings, dataset_id)
    except (service.InUse, service.Missing) as error:
        raise _refuse(error) from error
    return Response(status_code=204)


@router.delete("/experiments/{experiment_id}", status_code=204)
def delete_experiment(experiment_id: int, engine: Db, settings: Config, guard: Guarded) -> Response:
    guard.experiment(experiment_id, Action.EDIT)
    try:
        service.delete_experiment(engine, settings, experiment_id)
    except (service.InUse, service.Missing) as error:
        raise _refuse(error) from error
    return Response(status_code=204)


@router.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: int, engine: Db, settings: Config, guard: Guarded) -> Response:
    guard.run(run_id, Action.EDIT)
    try:
        service.delete_run(engine, settings, run_id)
    except (service.InUse, service.Missing) as error:
        raise _refuse(error) from error
    return Response(status_code=204)
