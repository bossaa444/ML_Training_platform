"""What a job handler sees while it runs."""

import time
from typing import Any

from sqlalchemy import Engine

from mltp.jobs.service import JobService
from mltp.settings import Settings


class JobCancelled(Exception):  # noqa: N818 - reads better as a state than as an error
    """Raised inside a handler when the user asked the job to stop."""


class JobFailure(Exception):  # noqa: N818
    """Raise from a handler to fail the job with a code the frontend can translate."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class JobContext:
    def __init__(self, service: JobService, job_id: int, settings: Settings) -> None:
        self._service = service
        self.job_id = job_id
        self.settings = settings

    @property
    def engine(self) -> Engine:
        return self._service.engine

    def enqueue(self, job_type: str, params: dict[str, Any]) -> int:
        """Queue a follow-up job, for example a profile once an import has finished. It belongs
        to the same person as the job that queued it."""
        current = self._service.get(self.job_id)
        owner = current["created_by"] if current else None
        project_id = current["project_id"] if current else None
        return self._service.enqueue(job_type, params, created_by=owner, project_id=project_id)

    def cancel_requested(self) -> bool:
        return self._service.is_cancel_requested(self.job_id)

    def check_cancel(self) -> None:
        if self.cancel_requested():
            raise JobCancelled

    def progress(self, fraction: float, stage: str | None = None) -> None:
        """Report progress from 0 to 1. This is also where a long job notices a cancel."""
        self.check_cancel()
        self._service.set_progress(self.job_id, fraction, stage)

    def report(self, fraction: float, stage: str | None = None) -> None:
        """Report progress without checking for a cancel. Safe to call from a helper thread,
        where raising JobCancelled would be lost."""
        self._service.set_progress(self.job_id, fraction, stage)

    def log(self, line: str) -> None:
        self._service.append_log(self.job_id, line)

    def sleep(self, seconds: float, slice_seconds: float = 0.2) -> None:
        """Sleep in short slices so a cancel does not wait for the whole interval."""
        deadline = time.monotonic() + seconds
        while (remaining := deadline - time.monotonic()) > 0:
            self.check_cancel()
            time.sleep(min(slice_seconds, remaining))
        self.check_cancel()
