"""Experiments and their runs.

A run is one model trained once. Runs that share a dataset and a target are grouped into an
experiment, so they can be compared. If the job behind a run dies without updating it (the worker
was killed), the job's state is used when reading, so a run never stays "running" forever.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import ColumnElement, Engine, case, func, insert, select, update

from mltp.datasets.tables import datasets
from mltp.jobs.tables import jobs
from mltp.training.tables import (
    CANCELLED,
    FAILED,
    QUEUED,
    RUNNING,
    SUCCEEDED,
    experiments,
    runs,
)

Record = dict[str, Any]
ERROR_DETAIL_LIMIT = 2000
# The metrics a list of runs can be sorted by. A fixed list, so a request cannot choose a JSON path.
SORTABLE_METRICS = frozenset(
    {
        "accuracy",
        "balanced_accuracy",
        "precision_macro",
        "recall_macro",
        "f1_macro",
        "f1_weighted",
        "roc_auc",
        "log_loss",
        "r2",
        "rmse",
        "mae",
        "median_abs_error",
    }
)


def _utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _aware(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=UTC) if value else None


def _new_id(key: Any) -> int:
    if key is None:
        raise RuntimeError("insert did not return a primary key")
    return int(key[0])


def _public_run(row: Any, with_report: bool) -> Record:
    status = row["status"]
    error = (row["error_code"], row["error_params"], row["error_detail"])
    if status in (QUEUED, RUNNING) and row["job_status"] in (FAILED, CANCELLED):
        status = row["job_status"]
        error = (row["job_error_code"], {}, row["job_error_detail"])
    job = None
    if row["job_id"] is not None and row["job_status"] is not None:
        job = {
            "id": row["job_id"],
            "status": row["job_status"],
            "progress": row["job_progress"],
            "stage": row["job_stage"],
        }
    record: Record = {
        "id": row["id"],
        "experiment_id": row["experiment_id"],
        "dataset_id": row["dataset_id"],
        "project_id": row["project_id"],
        "dataset_version": row["dataset_version"],
        "status": status,
        "model_id": row["model_id"],
        "task": row["task"],
        "task_guessed": row["task_guessed"],
        "target": row["target"],
        "features": row["features"],
        "params": row["params"],
        "test_size": row["test_size"],
        "seed": row["seed"],
        "use_gpu": row["use_gpu"],
        "created_by": row["created_by"],
        "metrics": row["metrics"],
        "data_info": row["data_info"],
        "model_info": row["model_info"],
        "error_code": error[0],
        "error_params": error[1] or {},
        "error_detail": error[2],
        "created_at": _aware(row["created_at"]),
        "started_at": _aware(row["started_at"]),
        "finished_at": _aware(row["finished_at"]),
        "job": job,
    }
    if with_report:
        record["report"] = row["report"]
    return record


class TrainingService:
    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utcnow) -> None:
        self.engine = engine
        self._now = clock

    # ---- create ----------------------------------------------------------------------

    def experiment_for(
        self, dataset_id: int, target: str, name: str, created_by: str | None = None
    ) -> int:
        """The experiment for this dataset and target, made on first use."""
        with self.engine.begin() as conn:
            found = conn.execute(
                select(experiments.c.id).where(
                    experiments.c.dataset_id == dataset_id, experiments.c.target == target
                )
            ).scalar()
            if found is not None:
                return int(found)
            return _new_id(
                conn.execute(
                    insert(experiments).values(
                        name=name[:255],
                        dataset_id=dataset_id,
                        target=target,
                        created_by=created_by,
                        created_at=self._now(),
                    )
                ).inserted_primary_key
            )

    def create_run(
        self,
        *,
        experiment_id: int,
        dataset_version: int,
        model_id: str,
        task: str,
        task_guessed: bool,
        target: str,
        features: list[str],
        params: dict[str, Any],
        test_size: float,
        seed: int,
        use_gpu: bool,
        created_by: str | None = None,
    ) -> int:
        with self.engine.begin() as conn:
            return _new_id(
                conn.execute(
                    insert(runs).values(
                        experiment_id=experiment_id,
                        dataset_version=dataset_version,
                        status=QUEUED,
                        model_id=model_id,
                        task=task,
                        task_guessed=task_guessed,
                        target=target,
                        features=features,
                        params=params,
                        test_size=test_size,
                        seed=seed,
                        use_gpu=use_gpu,
                        created_by=created_by,
                        created_at=self._now(),
                    )
                ).inserted_primary_key
            )

    def attach_job(self, run_id: int, job_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(update(runs).where(runs.c.id == run_id).values(job_id=job_id))

    # ---- worker side -----------------------------------------------------------------

    def get_internal(self, run_id: int) -> Record | None:
        """The raw row, including the fingerprint of the model file. For the worker only."""
        with self.engine.connect() as conn:
            row = conn.execute(select(runs).where(runs.c.id == run_id)).mappings().first()
        return dict(row) if row else None

    def mark_running(self, run_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(runs)
                .where(runs.c.id == run_id)
                .values(status=RUNNING, started_at=self._now())
            )

    def mark_succeeded(self, run_id: int, result: dict[str, Any]) -> None:
        # a tabular result has ``versions`` at the top, an image result inside ``model``
        versions = result["versions"] if "versions" in result else result["model"].get("versions")
        with self.engine.begin() as conn:
            conn.execute(
                update(runs)
                .where(runs.c.id == run_id)
                .values(
                    status=SUCCEEDED,
                    metrics=result["metrics"],
                    report=result["report"],
                    data_info={**result["data"], "timings": result["timings"]},
                    model_info={**result["model"], "versions": versions},
                    model_sha256=result["model"]["sha256"],
                    error_code=None,
                    error_params=None,
                    error_detail=None,
                    finished_at=self._now(),
                )
            )

    def mark_failed(
        self,
        run_id: int,
        code: str,
        params: dict[str, Any] | None = None,
        detail: str | None = None,
        status: str = FAILED,
    ) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(runs)
                .where(runs.c.id == run_id)
                .values(
                    status=status,
                    error_code=code,
                    error_params=params or {},
                    error_detail=detail[:ERROR_DETAIL_LIMIT] if detail else None,
                    finished_at=self._now(),
                )
            )

    def mark_cancelled(self, run_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(runs)
                .where(runs.c.id == run_id)
                .values(status=CANCELLED, finished_at=self._now())
            )

    # ---- read ------------------------------------------------------------------------

    def _runs_query(self, with_report: bool) -> Any:
        columns = [c for c in runs.c if with_report or c.name != "report"]
        return select(
            *columns,
            experiments.c.dataset_id.label("dataset_id"),
            datasets.c.project_id.label("project_id"),
            jobs.c.status.label("job_status"),
            jobs.c.progress.label("job_progress"),
            jobs.c.stage.label("job_stage"),
            jobs.c.error_code.label("job_error_code"),
            jobs.c.error_detail.label("job_error_detail"),
        ).select_from(
            runs.join(experiments, experiments.c.id == runs.c.experiment_id)
            .join(datasets, datasets.c.id == experiments.c.dataset_id)
            .outerjoin(jobs, jobs.c.id == runs.c.job_id)
        )

    def get_run(self, run_id: int) -> Record | None:
        with self.engine.connect() as conn:
            row = conn.execute(self._runs_query(True).where(runs.c.id == run_id)).mappings().first()
        return _public_run(row, True) if row else None

    def list_runs(
        self,
        experiment_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
        *,
        status: str | None = None,
        model_id: str | None = None,
        sort: str = "created",
        descending: bool = True,
        project_ids: set[int] | None = None,
    ) -> tuple[list[Record], int]:
        """Runs, filtered by experiment, status or model and sorted by time or by a metric.

        ``sort`` is ``created``, ``model`` or the name of a metric (see ``SORTABLE_METRICS``);
        runs without that metric come last whichever way the sort goes. ``project_ids`` None means
        no filter; an empty set gives an empty page without a query.
        """
        if project_ids is not None and not project_ids:
            return [], 0
        conditions: list[ColumnElement[bool]] = []
        if project_ids is not None:
            conditions.append(datasets.c.project_id.in_(sorted(project_ids)))
        if experiment_id is not None:
            conditions.append(runs.c.experiment_id == experiment_id)
        if status is not None:
            # the same rule as `_public_run`: a run whose job died is shown as that job's state
            shown = case(
                (
                    runs.c.status.in_((QUEUED, RUNNING)) & jobs.c.status.in_((FAILED, CANCELLED)),
                    jobs.c.status,
                ),
                else_=runs.c.status,
            )
            conditions.append(shown == status)
        if model_id is not None:
            conditions.append(runs.c.model_id == model_id)
        base = self._runs_query(False).where(*conditions)
        count = (
            select(func.count())
            .select_from(
                runs.join(experiments, experiments.c.id == runs.c.experiment_id)
                .join(datasets, datasets.c.id == experiments.c.dataset_id)
                .outerjoin(jobs, jobs.c.id == runs.c.job_id)
            )
            .where(*conditions)
        )

        if sort in SORTABLE_METRICS:
            value = runs.c.metrics[sort].as_float()
            ordered = [value.is_(None), value.desc() if descending else value.asc()]
        elif sort == "model":
            ordered = [runs.c.model_id.desc() if descending else runs.c.model_id.asc()]
        else:
            ordered = []
        ordered.append(runs.c.id.desc() if descending else runs.c.id.asc())
        with self.engine.connect() as conn:
            total = conn.execute(count).scalar_one()
            rows = conn.execute(base.order_by(*ordered).limit(limit).offset(offset))
            items = [_public_run(r, False) for r in rows.mappings().all()]
        return items, int(total)

    def list_experiments(
        self, limit: int = 50, offset: int = 0, project_ids: set[int] | None = None
    ) -> tuple[list[Record], int]:
        """``project_ids`` None means no filter; an empty set gives an empty page, no query."""
        if project_ids is not None and not project_ids:
            return [], 0
        where = [] if project_ids is None else [datasets.c.project_id.in_(sorted(project_ids))]
        joined = experiments.join(datasets, datasets.c.id == experiments.c.dataset_id)
        run_count = (
            select(func.count()).where(runs.c.experiment_id == experiments.c.id).scalar_subquery()
        )
        with self.engine.connect() as conn:
            total = conn.execute(
                select(func.count()).select_from(joined).where(*where)
            ).scalar_one()
            rows = conn.execute(
                select(experiments, datasets.c.project_id, run_count.label("run_count"))
                .select_from(joined)
                .where(*where)
                .order_by(experiments.c.id.desc())
                .limit(limit)
                .offset(offset)
            )
            items = [
                {**dict(r), "created_at": _aware(r["created_at"])} for r in rows.mappings().all()
            ]
        return items, int(total)

    def get_experiment(self, experiment_id: int) -> Record | None:
        with self.engine.connect() as conn:
            row = (
                conn.execute(
                    select(experiments, datasets.c.project_id)
                    .select_from(
                        experiments.join(datasets, datasets.c.id == experiments.c.dataset_id)
                    )
                    .where(experiments.c.id == experiment_id)
                )
                .mappings()
                .first()
            )
        return {**dict(row), "created_at": _aware(row["created_at"])} if row else None
