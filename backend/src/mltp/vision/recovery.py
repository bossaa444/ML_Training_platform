"""Clean up image work that a dead worker left half done.

``JobService.recover_stale`` fails the jobs that were running. Here the rows and files that belong
to those jobs are put right: an image version still ``processing`` becomes failed and loses its
partial ``images/`` and ``data.parquet``; an image run still queued or running becomes failed and
loses its partial output folder. Tabular datasets are not touched.
"""

import contextlib
import shutil
from pathlib import Path

from sqlalchemy import Engine, select

from mltp.datasets.service import DatasetService
from mltp.datasets.tables import PROCESSING, dataset_versions, datasets
from mltp.jobs.tables import CANCELLED, FAILED, jobs
from mltp.settings import Settings
from mltp.training.service import TrainingService
from mltp.training.tables import experiments, runs

DEAD = (FAILED, CANCELLED)


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


def clean_stale_image_work(engine: Engine, settings: Settings) -> int:
    """Fail image versions and runs whose job is dead and remove their partial files.

    Returns how many versions and runs were put right.
    """
    count = 0
    datasets_service = DatasetService(engine)
    version_query = (
        select(
            dataset_versions.c.id,
            dataset_versions.c.dataset_id,
            dataset_versions.c.version,
            jobs.c.status,
            jobs.c.error_code,
            jobs.c.params,
        )
        .select_from(
            dataset_versions.join(datasets, datasets.c.id == dataset_versions.c.dataset_id).join(
                jobs, jobs.c.id == dataset_versions.c.job_id
            )
        )
        .where(
            datasets.c.kind == "image",
            dataset_versions.c.status == PROCESSING,
            jobs.c.status.in_(DEAD),
        )
    )
    with engine.connect() as conn:
        stale_versions = conn.execute(version_query).all()
    for version_id, dataset_id, number, job_status, error_code, params in stale_versions:
        version_dir = settings.datasets_dir / str(dataset_id) / f"v{number}"
        spool = settings.tmp_dir / f"ingest_images_{version_id}.duckdb"
        _remove(version_dir / "images")
        for leftover in (
            version_dir / "data.parquet",
            version_dir / "data.parquet.part",
            spool,
            spool.with_name(spool.name + ".wal"),
        ):
            _remove(leftover)
        source = params.get("source") if isinstance(params, dict) else None
        if isinstance(source, dict) and source.get("kind") == "zip" and source.get("path"):
            Path(str(source["path"])).unlink(missing_ok=True)
        with contextlib.suppress(OSError):
            version_dir.rmdir()
        datasets_service.mark_failed(
            version_id,
            error_code,
            None,
            status=CANCELLED if job_status == CANCELLED else FAILED,
        )
        count += 1

    training = TrainingService(engine)
    run_query = (
        select(runs.c.id, jobs.c.status, jobs.c.error_code, jobs.c.error_detail)
        .select_from(
            runs.join(experiments, experiments.c.id == runs.c.experiment_id)
            .join(datasets, datasets.c.id == experiments.c.dataset_id)
            .join(jobs, jobs.c.id == runs.c.job_id)
        )
        .where(
            datasets.c.kind == "image",
            runs.c.status.in_(("queued", "running")),
            jobs.c.status.in_(DEAD),
        )
    )
    with engine.connect() as conn:
        stale_runs = conn.execute(run_query).all()
    for run_id, job_status, error_code, error_detail in stale_runs:
        _remove(settings.runs_dir / str(run_id))
        training.mark_failed(
            run_id,
            error_code or "job.worker_restarted",
            None,
            error_detail,
            status=CANCELLED if job_status == CANCELLED else FAILED,
        )
        count += 1
    return count
