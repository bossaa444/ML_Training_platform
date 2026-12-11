import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from mltp.access.guard import Guarded
from mltp.access.policy import Action
from mltp.access.principal import CurrentPrincipal
from mltp.auth.deps import CurrentUser
from mltp.core.errors import ApiError
from mltp.jobs.registry import REGISTRY
from mltp.jobs.schemas import JobCreate, JobList, JobOut, JobSummary
from mltp.jobs.service import JobService
from mltp.jobs.tables import STATUSES, TERMINAL

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

KEEP_ALIVE_SECONDS = 15.0


def get_job_service(request: Request) -> JobService:
    return cast(JobService, request.app.state.job_service)


Service = Annotated[JobService, Depends(get_job_service)]


def _require(service: JobService, job_id: int) -> dict[str, Any]:
    record = service.get(job_id)
    if record is None:
        raise ApiError(404, "job.not_found", {"id": job_id})
    return record


@router.post("", response_model=JobOut, status_code=201)
def create_job(body: JobCreate, service: Service, who: CurrentUser, guard: Guarded) -> JobOut:
    if body.project_id is None:
        raise ApiError(422, "project.required")
    guard.project(body.project_id, Action.EDIT)
    job_type = REGISTRY.get(body.type)
    if job_type is None:
        raise ApiError(422, "job.unknown_type", {"type": body.type})
    try:
        params = job_type.params_model.model_validate(body.params)
    except ValidationError as error:
        raise ApiError(
            422,
            "job.invalid_params",
            {"errors": error.errors(include_url=False, include_context=False, include_input=False)},
        ) from error
    job_id = service.enqueue(
        job_type.name, params.model_dump(), created_by=who, project_id=body.project_id
    )
    return JobOut.model_validate(_require(service, job_id))


@router.get("", response_model=JobList)
def list_jobs(
    service: Service,
    principal: CurrentPrincipal,
    project_id: Annotated[int | None, Query()] = None,
    status: Annotated[list[str] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> JobList:
    unknown = [s for s in status or [] if s not in STATUSES]
    if unknown:
        raise ApiError(422, "job.invalid_status", {"status": unknown})
    items, total = service.list_jobs(status, limit, offset, principal.visible(project_id))
    return JobList(items=[JobOut.model_validate(i) for i in items], total=total)


@router.get("/summary", response_model=JobSummary)
def job_summary(
    service: Service,
    principal: CurrentPrincipal,
    project_id: Annotated[int | None, Query()] = None,
) -> JobSummary:
    return JobSummary(**service.summary(principal.visible(project_id)))


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, service: Service, guard: Guarded) -> JobOut:
    guard.job(job_id, Action.READ)
    return JobOut.model_validate(_require(service, job_id))


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, service: Service, guard: Guarded) -> JobOut:
    guard.job(job_id, Action.EDIT)
    outcome = service.cancel(job_id)
    if outcome == "missing":
        raise ApiError(404, "job.not_found", {"id": job_id})
    if outcome == "terminal":
        raise ApiError(409, "job.not_cancellable", {"id": job_id})
    return JobOut.model_validate(_require(service, job_id))


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def _job_events(
    request: Request, service: JobService, job_id: int, poll: float
) -> AsyncIterator[str]:
    """Send the job whenever its version changes, then ``end`` once it is finished.

    State lives in the database, not in this connection, so a stream can be reopened at any
    time and a server restart loses nothing. Intermediate versions may be skipped between polls;
    the order of what is sent never goes backwards.
    """
    last_version = -1
    idle = 0.0
    while not await request.is_disconnected():
        record = await asyncio.to_thread(service.get, job_id)
        if record is None:
            yield _sse("error", {"code": "job.not_found"})
            return
        if record["version"] != last_version:
            last_version = record["version"]
            idle = 0.0
            yield _sse("job", JobOut.model_validate(record).model_dump(mode="json"))
            if record["status"] in TERMINAL:
                yield _sse("end", {})
                return
        else:
            idle += poll
            if idle >= KEEP_ALIVE_SECONDS:
                idle = 0.0
                yield ": keep-alive\n\n"
        await asyncio.sleep(poll)


@router.get("/{job_id}/events")
async def job_events(
    job_id: int, request: Request, service: Service, guard: Guarded
) -> StreamingResponse:
    await asyncio.to_thread(guard.job, job_id, Action.READ)
    await asyncio.to_thread(_require, service, job_id)
    poll = float(request.app.state.settings.sse_poll_seconds)
    return StreamingResponse(
        _job_events(request, service, job_id, poll),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
