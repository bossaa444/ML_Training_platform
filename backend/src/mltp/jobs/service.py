"""The job queue. Every state change is one SQL statement, so it is atomic without app locks.

A job moves queued -> running -> succeeded | failed | cancelled and never backwards. Each change
bumps ``version`` and ``updated_at`` so a reader can tell cheaply whether anything changed.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import Engine, func, insert, select, update

from mltp.connectors.tables import connectors
from mltp.datasets.tables import datasets
from mltp.jobs.tables import CANCELLED, FAILED, QUEUED, RUNNING, STATUSES, SUCCEEDED, jobs

LOG_LIMIT = 64 * 1024  # characters kept per job; the oldest lines are dropped first
DETAIL_LIMIT = 2000

CancelOutcome = Literal["cancelled", "requested", "terminal", "missing"]
JobRecord = dict[str, Any]


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _record(mapping: Any) -> JobRecord:
    """Row to dict, with datetimes marked as UTC (SQLite stores them naive)."""
    record = dict(mapping)
    for key in ("created_at", "started_at", "finished_at", "updated_at"):
        if record[key] is not None:
            record[key] = record[key].replace(tzinfo=UTC)
    return record


class JobService:
    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utcnow) -> None:
        self.engine = engine
        self._now = clock

    # ---- create and read -------------------------------------------------------------

    def enqueue(
        self,
        job_type: str,
        params: dict[str, Any],
        created_by: str | None = None,
        project_id: int | None = None,
    ) -> int:
        now = self._now()
        stmt = insert(jobs).values(
            type=job_type,
            params=params,
            status=QUEUED,
            progress=0.0,
            log="",
            cancel_requested=False,
            created_by=created_by,
            project_id=project_id,
            created_at=now,
            updated_at=now,
            version=0,
        )
        with self.engine.begin() as conn:
            key = conn.execute(stmt).inserted_primary_key
        if key is None:  # cannot happen for an autoincrement key; keeps the types honest
            raise RuntimeError("insert did not return a primary key")
        return int(key[0])

    def get(self, job_id: int) -> JobRecord | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(jobs).where(jobs.c.id == job_id)).mappings().first()
        return _record(row) if row else None

    def project_of_dataset(self, dataset_id: int) -> int | None:
        with self.engine.connect() as conn:
            return conn.execute(
                select(datasets.c.project_id).where(datasets.c.id == dataset_id)
            ).scalar_one_or_none()

    def project_of_connector(self, connector_id: int) -> int | None:
        with self.engine.connect() as conn:
            return conn.execute(
                select(connectors.c.project_id).where(connectors.c.id == connector_id)
            ).scalar_one_or_none()

    def list_jobs(
        self,
        statuses: Sequence[str] | None = None,
        limit: int = 50,
        offset: int = 0,
        project_ids: set[int] | None = None,
    ) -> tuple[list[JobRecord], int]:
        """``project_ids`` None means no filter; an empty set gives an empty page, no query."""
        if project_ids is not None and not project_ids:
            return [], 0
        where = [jobs.c.status.in_(list(statuses))] if statuses else []
        if project_ids is not None:
            where.append(jobs.c.project_id.in_(sorted(project_ids)))
        with self.engine.connect() as conn:
            total = conn.execute(select(func.count()).select_from(jobs).where(*where)).scalar_one()
            rows = (
                conn.execute(
                    select(jobs)
                    .where(*where)
                    .order_by(jobs.c.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
                .mappings()
                .all()
            )
        return [_record(r) for r in rows], int(total)

    def summary(self, project_ids: set[int] | None = None) -> dict[str, int]:
        counts = dict.fromkeys(STATUSES, 0)
        if project_ids is not None and not project_ids:
            return counts
        query = select(jobs.c.status, func.count()).group_by(jobs.c.status)
        if project_ids is not None:
            query = query.where(jobs.c.project_id.in_(sorted(project_ids)))
        with self.engine.connect() as conn:
            for status, count in conn.execute(query):
                counts[status] = int(count)
        return counts

    # ---- worker side -----------------------------------------------------------------

    def claim(self, limit: int) -> int | None:
        """Take the oldest queued job unless ``limit`` jobs are already running.

        One UPDATE does the choosing and the claiming under SQLite's write lock, so two workers
        can never receive the same job and the limit holds across workers.
        """
        now = self._now()
        oldest_queued = (
            select(jobs.c.id).where(jobs.c.status == QUEUED).order_by(jobs.c.id).limit(1)
        ).scalar_subquery()
        running = (
            select(func.count()).select_from(jobs).where(jobs.c.status == RUNNING)
        ).scalar_subquery()
        stmt = (
            update(jobs)
            .where(jobs.c.id == oldest_queued, jobs.c.status == QUEUED, running < limit)
            .values(status=RUNNING, started_at=now, updated_at=now, version=jobs.c.version + 1)
            .returning(jobs.c.id)
        )
        with self.engine.begin() as conn:
            row = conn.execute(stmt).first()
        return int(row[0]) if row else None

    def recover_stale(self) -> int:
        """Fail jobs left ``running`` by a worker that died. Call once when a worker starts.

        Assumes a single worker process owns the queue; running several would need a heartbeat.
        """
        now = self._now()
        stmt = (
            update(jobs)
            .where(jobs.c.status == RUNNING)
            .values(
                status=FAILED,
                error_code="job.worker_restarted",
                finished_at=now,
                updated_at=now,
                version=jobs.c.version + 1,
            )
        )
        with self.engine.begin() as conn:
            return int(conn.execute(stmt).rowcount)

    def set_progress(self, job_id: int, fraction: float, stage: str | None = None) -> None:
        values: dict[str, Any] = {
            "progress": min(1.0, max(0.0, fraction)),
            "updated_at": self._now(),
            "version": jobs.c.version + 1,
        }
        if stage is not None:
            values["stage"] = stage[:128]
        self._update_running(job_id, values)

    def append_log(self, job_id: int, line: str) -> None:
        values: dict[str, Any] = {
            "log": func.substr(jobs.c.log + line + "\n", -LOG_LIMIT),
            "updated_at": self._now(),
            "version": jobs.c.version + 1,
        }
        self._update_running(job_id, values)

    def finish_ok(self, job_id: int, result: dict[str, Any] | None) -> None:
        now = self._now()
        self._update_running(
            job_id,
            {
                "status": SUCCEEDED,
                "progress": 1.0,
                "result": result,
                "finished_at": now,
                "updated_at": now,
                "version": jobs.c.version + 1,
            },
        )

    def fail(self, job_id: int, code: str, detail: str | None = None) -> None:
        now = self._now()
        self._update_running(
            job_id,
            {
                "status": FAILED,
                "error_code": code,
                "error_detail": detail[:DETAIL_LIMIT] if detail else None,
                "finished_at": now,
                "updated_at": now,
                "version": jobs.c.version + 1,
            },
        )

    def mark_cancelled(self, job_id: int) -> None:
        now = self._now()
        self._update_running(
            job_id,
            {
                "status": CANCELLED,
                "finished_at": now,
                "updated_at": now,
                "version": jobs.c.version + 1,
            },
        )

    def is_cancel_requested(self, job_id: int) -> bool:
        with self.engine.connect() as conn:
            value = conn.execute(
                select(jobs.c.cancel_requested).where(jobs.c.id == job_id)
            ).scalar_one_or_none()
        return bool(value)

    # ---- user side -------------------------------------------------------------------

    def cancel(self, job_id: int) -> CancelOutcome:
        """Cancel a queued job at once, or ask a running one to stop at its next check."""
        now = self._now()
        bump = {"updated_at": now, "version": jobs.c.version + 1}
        with self.engine.begin() as conn:
            queued = conn.execute(
                update(jobs)
                .where(jobs.c.id == job_id, jobs.c.status == QUEUED)
                .values(status=CANCELLED, finished_at=now, **bump)
            )
            if queued.rowcount:
                return "cancelled"
            running = conn.execute(
                update(jobs)
                .where(jobs.c.id == job_id, jobs.c.status == RUNNING)
                .values(cancel_requested=True, **bump)
            )
            if running.rowcount:
                return "requested"
            exists = conn.execute(select(jobs.c.id).where(jobs.c.id == job_id)).first()
        return "terminal" if exists else "missing"

    # ---- internals -------------------------------------------------------------------

    def _update_running(self, job_id: int, values: dict[str, Any]) -> None:
        """Only a running job changes; a finished job is never overwritten by a late update."""
        with self.engine.begin() as conn:
            conn.execute(
                update(jobs).where(jobs.c.id == job_id, jobs.c.status == RUNNING).values(**values)
            )
