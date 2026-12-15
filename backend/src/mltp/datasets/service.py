"""Datasets and their versions.

An upload creates a dataset with version 1 in the ``processing`` state; the ingest job turns it
``ready`` (or ``failed``). If the job dies without updating the row (the worker was killed), the
job's own state is used when reading, so a version never stays "processing" forever.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, func, insert, select, update

from mltp.datasets.tables import PROCESSING, READY, dataset_versions, datasets
from mltp.jobs.tables import jobs

DETAIL_LIMIT = 2000
Record = dict[str, Any]


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value else None


def _new_id(primary_key: Any) -> int:
    """The id of a row just inserted. An autoincrement key is always returned; the check keeps
    the types honest."""
    if primary_key is None:
        raise RuntimeError("insert did not return a primary key")
    return int(primary_key[0])


def _public_version(row: Any) -> Record:
    """A version for the API: no server paths, and the status reflects the job if it died."""
    status = row["status"]
    error_code = row["error_code"]
    error_detail = row["error_detail"]
    if status == PROCESSING and row["job_status"] in ("failed", "cancelled"):
        status = row["job_status"]
        error_code = row["job_error_code"]
        error_detail = row["job_error_detail"]
    job = None
    if row["job_id"] is not None and row["job_status"] is not None:
        job = {
            "id": row["job_id"],
            "status": row["job_status"],
            "progress": row["job_progress"],
            "stage": row["job_stage"],
        }
    return {
        "id": row["id"],
        "dataset_id": row["dataset_id"],
        "version": row["version"],
        "status": status,
        "original_filename": row["original_filename"],
        "source_bytes": row["source_bytes"],
        "encoding": row["encoding"],
        "rows": row["rows"],
        "columns": row["columns"],
        "size_bytes": row["size_bytes"],
        "types_inferred": row["types_inferred"],
        "warnings": row["warnings"] or [],
        "source_version": row["source_version"],
        "recipe": row["recipe"],
        "error_code": error_code,
        "error_detail": error_detail,
        "created_at": _aware(row["created_at"]),
        "ready_at": _aware(row["ready_at"]),
        "job": job,
    }


class DatasetService:
    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utcnow) -> None:
        self.engine = engine
        self._now = clock

    # ---- create ----------------------------------------------------------------------

    def create_upload(
        self,
        *,
        name: str,
        original_filename: str,
        source_bytes: int,
        raw_path: str,
        encoding_choice: str,
        project_id: int,
        created_by: str | None = None,
        kind: str = "table",
    ) -> tuple[int, int]:
        """Create a dataset and its first version. Returns (dataset_id, version_id)."""
        now = self._now()
        with self.engine.begin() as conn:
            dataset_id = _new_id(
                conn.execute(
                    insert(datasets).values(
                        name=name[:255],
                        kind=kind,
                        created_by=created_by,
                        created_at=now,
                        project_id=project_id,
                    )
                ).inserted_primary_key
            )
            version_id = _new_id(
                conn.execute(
                    insert(dataset_versions).values(
                        dataset_id=dataset_id,
                        version=1,
                        status=PROCESSING,
                        original_filename=original_filename,
                        source_bytes=source_bytes,
                        encoding_choice=encoding_choice,
                        raw_path=raw_path,
                        warnings=[],
                        created_at=now,
                    )
                ).inserted_primary_key
            )
        return dataset_id, version_id

    def create_derived(
        self, dataset_id: int, source: Record, recipe: dict[str, Any]
    ) -> tuple[int, int]:
        """A new version made from ``source`` by ``recipe``. Returns (version_id, number).

        The source version is never touched; the new one starts as ``processing``.
        """
        with self.engine.begin() as conn:
            latest = conn.execute(
                select(func.max(dataset_versions.c.version)).where(
                    dataset_versions.c.dataset_id == dataset_id
                )
            ).scalar_one()
            number = int(latest or 0) + 1
            version_id = _new_id(
                conn.execute(
                    insert(dataset_versions).values(
                        dataset_id=dataset_id,
                        version=number,
                        status=PROCESSING,
                        original_filename=source["original_filename"],
                        source_bytes=source["size_bytes"] or source["source_bytes"],
                        encoding_choice="auto",
                        warnings=[],
                        source_version=source["version"],
                        recipe=recipe,
                        created_at=self._now(),
                    )
                ).inserted_primary_key
            )
        return version_id, number

    def create_import(
        self,
        *,
        dataset_id: int | None,
        name: str,
        label: str,
        project_id: int,
        created_by: str | None = None,
    ) -> tuple[int, int, int]:
        """A version for data that arrives by a connector rather than an upload.

        With no ``dataset_id`` a new dataset is made (version 1); with one, the next version of
        that dataset, which is how a refresh keeps the older versions. Returns
        ``(dataset_id, version_id, number)``; the version starts as ``processing``.
        """
        now = self._now()
        with self.engine.begin() as conn:
            if dataset_id is None:
                dataset_id = _new_id(
                    conn.execute(
                        insert(datasets).values(
                            name=name[:255],
                            created_by=created_by,
                            created_at=now,
                            project_id=project_id,
                        )
                    ).inserted_primary_key
                )
            latest = conn.execute(
                select(func.max(dataset_versions.c.version)).where(
                    dataset_versions.c.dataset_id == dataset_id
                )
            ).scalar_one()
            number = int(latest or 0) + 1
            version_id = _new_id(
                conn.execute(
                    insert(dataset_versions).values(
                        dataset_id=dataset_id,
                        version=number,
                        status=PROCESSING,
                        original_filename=label[:255],
                        source_bytes=0,
                        encoding_choice="auto",
                        warnings=[],
                        created_at=now,
                    )
                ).inserted_primary_key
            )
        return dataset_id, version_id, number

    def list_recipes(self, limit: int = 100, project_ids: set[int] | None = None) -> list[Record]:
        """Recipes that produced a version, newest first, for reusing on another dataset.

        ``project_ids`` None means no filter; an empty set gives an empty list, no query."""
        if project_ids is not None and not project_ids:
            return []
        stmt = (
            select(
                datasets.c.id.label("dataset_id"),
                datasets.c.name.label("dataset_name"),
                dataset_versions.c.version,
                dataset_versions.c.recipe,
                dataset_versions.c.created_at,
            )
            .select_from(
                dataset_versions.join(datasets, datasets.c.id == dataset_versions.c.dataset_id)
            )
            .where(dataset_versions.c.recipe.is_not(None))
            .order_by(dataset_versions.c.id.desc())
            .limit(limit)
        )
        if project_ids is not None:
            stmt = stmt.where(datasets.c.project_id.in_(sorted(project_ids)))
        with self.engine.connect() as conn:
            rows = conn.execute(stmt).mappings().all()
        return [{**r, "created_at": _aware(r["created_at"])} for r in rows]

    def attach_job(self, version_id: int, job_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(dataset_versions)
                .where(dataset_versions.c.id == version_id)
                .values(job_id=job_id)
            )

    # ---- worker side -----------------------------------------------------------------

    def get_version(self, version_id: int) -> Record | None:
        """The raw row, including server paths. For the ingest job only, never the API."""
        with self.engine.connect() as conn:
            row = (
                conn.execute(select(dataset_versions).where(dataset_versions.c.id == version_id))
                .mappings()
                .first()
            )
        return dict(row) if row else None

    def mark_ready(
        self,
        version_id: int,
        *,
        parquet_path: str,
        rows: int,
        columns: list[dict[str, str]],
        size_bytes: int,
        encoding: str,
        types_inferred: bool,
        warnings: Sequence[str],
    ) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(dataset_versions)
                .where(dataset_versions.c.id == version_id)
                .values(
                    status=READY,
                    parquet_path=parquet_path,
                    raw_path=None,
                    rows=rows,
                    columns=columns,
                    size_bytes=size_bytes,
                    encoding=encoding,
                    types_inferred=types_inferred,
                    warnings=list(warnings),
                    error_code=None,
                    error_detail=None,
                    ready_at=self._now(),
                )
            )

    def mark_failed(
        self, version_id: int, code: str | None, detail: str | None, status: str = "failed"
    ) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(dataset_versions)
                .where(dataset_versions.c.id == version_id)
                .values(
                    status=status,
                    raw_path=None,
                    error_code=code,
                    error_detail=detail[:DETAIL_LIMIT] if detail else None,
                )
            )

    def set_profile(self, version_id: int, profile: dict[str, Any]) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(dataset_versions)
                .where(dataset_versions.c.id == version_id)
                .values(profile=profile)
            )

    def attach_profile_job(self, version_id: int, job_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(dataset_versions)
                .where(dataset_versions.c.id == version_id)
                .values(profile_job_id=job_id, profile=None)
            )

    # ---- read ------------------------------------------------------------------------

    def find_version(self, dataset_id: int, version: int) -> Record | None:
        """The raw row of one version, including its Parquet path. Server side only."""
        with self.engine.connect() as conn:
            row = (
                conn.execute(
                    select(dataset_versions).where(
                        dataset_versions.c.dataset_id == dataset_id,
                        dataset_versions.c.version == version,
                    )
                )
                .mappings()
                .first()
            )
        return dict(row) if row else None

    def get_profile(self, dataset_id: int, version: int) -> Record | None:
        """The profile and where its job stands. ``None`` if the version does not exist."""
        record = self.find_version(dataset_id, version)
        if record is None:
            return None
        if record["profile"] is not None:
            return {
                "status": "ready",
                "progress": 1.0,
                "error_code": None,
                "job_id": None,
                "profile": record["profile"],
            }
        job_id = record["profile_job_id"]
        if job_id is None:
            return {
                "status": "none",
                "progress": 0.0,
                "error_code": None,
                "job_id": None,
                "profile": None,
            }
        with self.engine.connect() as conn:
            job = conn.execute(select(jobs).where(jobs.c.id == job_id)).mappings().first()
        if job is None or job["status"] in ("failed", "cancelled", "succeeded"):
            # "succeeded" without a stored profile means the result was lost: treat as failed.
            return {
                "status": "failed",
                "progress": 0.0,
                "error_code": (job["error_code"] if job else None) or "dataset.profile_failed",
                "job_id": job_id,
                "profile": None,
            }
        return {
            "status": "processing",
            "progress": float(job["progress"]),
            "error_code": None,
            "job_id": job_id,
            "profile": None,
        }

    def _versions_query(self) -> Any:
        # The profile can be large and the lists do not show it, so it is left out here.
        return select(
            *[c for c in dataset_versions.c if c.name != "profile"],
            jobs.c.status.label("job_status"),
            jobs.c.progress.label("job_progress"),
            jobs.c.stage.label("job_stage"),
            jobs.c.error_code.label("job_error_code"),
            jobs.c.error_detail.label("job_error_detail"),
        ).select_from(dataset_versions.outerjoin(jobs, jobs.c.id == dataset_versions.c.job_id))

    def list_datasets(
        self, limit: int = 50, offset: int = 0, project_ids: set[int] | None = None
    ) -> tuple[list[Record], int]:
        """``project_ids`` None means no filter; an empty set gives an empty page, no query."""
        if project_ids is not None and not project_ids:
            return [], 0
        where = [] if project_ids is None else [datasets.c.project_id.in_(sorted(project_ids))]
        with self.engine.connect() as conn:
            total = conn.execute(
                select(func.count()).select_from(datasets).where(*where)
            ).scalar_one()
            rows = (
                conn.execute(
                    select(datasets)
                    .where(*where)
                    .order_by(datasets.c.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
                .mappings()
                .all()
            )
            ids = [r["id"] for r in rows]
            versions = (
                conn.execute(
                    self._versions_query()
                    .where(dataset_versions.c.dataset_id.in_(ids))
                    .order_by(dataset_versions.c.dataset_id, dataset_versions.c.version.desc())
                )
                .mappings()
                .all()
                if ids
                else []
            )
        latest: dict[int, Record] = {}
        for version in versions:
            latest.setdefault(version["dataset_id"], _public_version(version))
        items = [
            {
                "id": r["id"],
                "name": r["name"],
                "project_id": r["project_id"],
                "kind": r["kind"],
                "created_by": r["created_by"],
                "created_at": _aware(r["created_at"]),
                "latest": latest.get(r["id"]),
            }
            for r in rows
        ]
        return items, int(total)

    def get_dataset(self, dataset_id: int) -> Record | None:
        with self.engine.connect() as conn:
            row = (
                conn.execute(select(datasets).where(datasets.c.id == dataset_id)).mappings().first()
            )
            if row is None:
                return None
            versions = (
                conn.execute(
                    self._versions_query()
                    .where(dataset_versions.c.dataset_id == dataset_id)
                    .order_by(dataset_versions.c.version.desc())
                )
                .mappings()
                .all()
            )
        return {
            "id": row["id"],
            "name": row["name"],
            "project_id": row["project_id"],
            "kind": row["kind"],
            "created_by": row["created_by"],
            "created_at": _aware(row["created_at"]),
            "versions": [_public_version(v) for v in versions],
        }
