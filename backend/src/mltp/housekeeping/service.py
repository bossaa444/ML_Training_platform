"""Remove what is no longer wanted: datasets, experiments, runs, and the files that belong to them.

The database rows go first and in one step (the foreign keys remove the runs of a dataset and the
versions of a dataset), then the files. A file that cannot be removed is left for the next time
rather than failing a delete that has already happened.
"""

import shutil
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, delete, select

from mltp.datasets.tables import PROCESSING, dataset_versions, datasets
from mltp.jobs.tables import QUEUED, RUNNING, jobs
from mltp.settings import Settings
from mltp.training.service import TrainingService
from mltp.training.tables import experiments, runs


class InUse(Exception):  # noqa: N818 - says what is wrong, like a state
    """Something is still running that needs what was asked to be deleted."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Missing(Exception):  # noqa: N818
    def __init__(self, code: str, key: int) -> None:
        super().__init__(code)
        self.code = code
        self.key = key


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def _prediction_files(engine: Engine, settings: Settings, *, run_ids: set[int]) -> list[Path]:
    """Result files of batch predictions made with any of these runs."""
    found: list[Path] = []
    with engine.connect() as conn:
        rows = conn.execute(
            select(jobs.c.id, jobs.c.result).where(
                jobs.c.type.in_(("batch_predict", "batch_predict_images"))
            )
        ).all()
    for job_id, result in rows:
        if isinstance(result, dict) and result.get("run_id") in run_ids:
            fmt = result.get("format", "csv")
            found.append(settings.predictions_dir / f"{job_id}.{fmt}")
    return found


def _active_runs(training: TrainingService, run_ids: list[int]) -> bool:
    for run_id in run_ids:
        record = training.get_run(run_id)
        if record and record["status"] in ("queued", "running"):
            return True
    return False


def _predicting(
    engine: Engine, *, run_ids: list[int] | None = None, dataset_id: int | None = None
) -> bool:
    """Is an image batch prediction waiting or running that uses these runs or this dataset?"""
    wanted = set(run_ids or [])
    with engine.connect() as conn:
        rows = conn.execute(
            select(jobs.c.params).where(
                jobs.c.type == "batch_predict_images",
                jobs.c.status.in_((QUEUED, RUNNING)),
            )
        ).scalars()
        for params in rows:
            if not isinstance(params, dict):
                continue
            if params.get("run_id") in wanted:
                return True
            if dataset_id is not None and params.get("dataset_id") == dataset_id:
                return True
    return False


def delete_runs(engine: Engine, settings: Settings, run_ids: list[int]) -> None:
    """Delete these runs, their models and the prediction files made from them."""
    if not run_ids:
        return
    files = _prediction_files(engine, settings, run_ids=set(run_ids))
    with engine.begin() as conn:
        conn.execute(delete(runs).where(runs.c.id.in_(run_ids)))
    for run_id in run_ids:
        _remove(settings.runs_dir / str(run_id))
    for path in files:
        _remove(path)


def delete_run(engine: Engine, settings: Settings, run_id: int) -> None:
    training = TrainingService(engine)
    record = training.get_run(run_id)
    if record is None:
        raise Missing("training.run_not_found", run_id)
    if record["status"] in ("queued", "running") or _predicting(engine, run_ids=[run_id]):
        raise InUse("training.run_in_use")
    delete_runs(engine, settings, [run_id])


def _run_ids(
    engine: Engine, *, experiment_id: int | None = None, dataset_id: int | None = None
) -> list[int]:
    statement = select(runs.c.id).select_from(
        runs.join(experiments, experiments.c.id == runs.c.experiment_id)
    )
    if experiment_id is not None:
        statement = statement.where(experiments.c.id == experiment_id)
    if dataset_id is not None:
        statement = statement.where(experiments.c.dataset_id == dataset_id)
    with engine.connect() as conn:
        return [int(r) for r in conn.execute(statement).scalars()]


def delete_experiment(engine: Engine, settings: Settings, experiment_id: int) -> None:
    training = TrainingService(engine)
    if training.get_experiment(experiment_id) is None:
        raise Missing("training.experiment_not_found", experiment_id)
    ids = _run_ids(engine, experiment_id=experiment_id)
    if _active_runs(training, ids) or _predicting(engine, run_ids=ids):
        raise InUse("training.run_in_use")
    delete_runs(engine, settings, ids)
    with engine.begin() as conn:
        conn.execute(delete(experiments).where(experiments.c.id == experiment_id))


def delete_dataset(engine: Engine, settings: Settings, dataset_id: int) -> None:
    """Delete a dataset, all its versions, its experiments and the models trained on it."""
    with engine.connect() as conn:
        exists = conn.execute(select(datasets.c.id).where(datasets.c.id == dataset_id)).first()
        building = conn.execute(
            select(dataset_versions.c.id).where(
                dataset_versions.c.dataset_id == dataset_id,
                dataset_versions.c.status == PROCESSING,
            )
        ).first()
    if exists is None:
        raise Missing("dataset.not_found", dataset_id)
    ids = _run_ids(engine, dataset_id=dataset_id)
    if (
        building is not None
        or _active_runs(TrainingService(engine), ids)
        or _predicting(engine, run_ids=ids, dataset_id=dataset_id)
    ):
        raise InUse("dataset.in_use")
    delete_runs(engine, settings, ids)
    with engine.begin() as conn:
        conn.execute(delete(datasets).where(datasets.c.id == dataset_id))
    _remove(settings.datasets_dir / str(dataset_id))


def state_of(engine: Engine) -> dict[str, Any]:
    """How much there is to clean up, for the System page."""
    with engine.connect() as conn:
        return {
            "datasets": len(conn.execute(select(datasets.c.id)).all()),
            "runs": len(conn.execute(select(runs.c.id)).all()),
        }
