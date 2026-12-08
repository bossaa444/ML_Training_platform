"""Run one claimed job to its end state."""

import logging

from mltp.jobs.context import JobCancelled, JobContext, JobFailure
from mltp.jobs.registry import REGISTRY
from mltp.jobs.service import JobService
from mltp.settings import Settings, get_settings

log = logging.getLogger(__name__)


def run_job(service: JobService, job_id: int, settings: Settings | None = None) -> None:
    record = service.get(job_id)
    if record is None:
        return
    job_type = REGISTRY.get(record["type"])
    if job_type is None:
        service.fail(job_id, "job.unknown_type", record["type"])
        return

    ctx = JobContext(service, job_id, settings or get_settings())
    try:
        params = job_type.params_model.model_validate(record["params"])
        result = job_type.run(ctx, params)
        service.finish_ok(job_id, result)
    except JobCancelled:
        service.mark_cancelled(job_id)
    except JobFailure as failure:
        service.fail(job_id, failure.code, failure.detail)
    except Exception as error:  # noqa: BLE001 - a handler bug must fail its job, not the worker
        log.exception("job %s crashed", job_id)
        service.fail(job_id, "job.failed", f"{type(error).__name__}: {error}")
