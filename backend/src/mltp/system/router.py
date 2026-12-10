from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request

from mltp import __version__
from mltp.jobs.service import JobService
from mltp.settings import Settings
from mltp.system import stats
from mltp.system.schemas import HealthResponse, StatsOut

router = APIRouter(prefix="/api", tags=["system"])


def _settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def _jobs(request: Request) -> JobService:
    return cast(JobService, request.app.state.job_service)


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", version=__version__)


@router.get("/system/stats", response_model=StatsOut)
def system_stats(
    settings: Annotated[Settings, Depends(_settings)],
    jobs: Annotated[JobService, Depends(_jobs)],
) -> StatsOut:
    """The state of this machine and of the job queue, for the System page."""
    snapshot: dict[str, Any] = stats.collect(settings)
    return StatsOut(version=__version__, queue=jobs.summary(), **snapshot)
