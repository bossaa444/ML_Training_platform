"""With logins off every request is an admin: it can make a project (no owner row, there is no
account) and do everything in it, and what it makes keeps its ``project_id``."""

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select

from mltp.access.tables import project_members
from mltp.connectors.tables import connectors
from mltp.datasets.tables import datasets
from mltp.jobs.service import JobService
from mltp.jobs.tables import jobs
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

CSV = "id,name,temp\n" + "".join(f"{i},item {i % 4},{i * 1.5}\n" for i in range(1, 21))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    files = tmp_path / "files"  # the folder a server-files connector may read from
    files.mkdir()
    (files / "d.csv").write_text(CSV)
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        files_dirs=[files],
        auth_enabled=False,
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        gpu="off",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


def project_id_of(engine: Engine, table: object, row_id: int) -> int | None:
    with engine.connect() as conn:
        return conn.execute(
            select(table.c.project_id).where(table.c.id == row_id)  # type: ignore[attr-defined]
        ).scalar_one()


def test_with_logins_off_a_request_can_use_a_project_it_made(
    client: TestClient, settings: Settings
) -> None:
    engine: Engine = client.app.state.engine  # type: ignore[attr-defined]

    made = client.post("/api/projects", json={"name": "Open"})
    assert made.status_code == 201, made.text
    pid = made.json()["id"]
    with engine.connect() as conn:  # no account, so nobody is made its owner
        members = conn.execute(select(func.count()).select_from(project_members)).scalar_one()
    assert members == 0
    assert pid in [p["id"] for p in client.get("/api/projects").json()]

    uploaded = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": pid},
        content=CSV.encode(),
    )
    assert uploaded.status_code == 202, uploaded.text
    dataset_id = uploaded.json()["dataset_id"]
    run_jobs(client, settings)
    rows = client.get(f"/api/datasets/{dataset_id}/versions/1/rows")
    assert rows.status_code == 200 and rows.json()["total"] == 20

    job = client.post("/api/jobs", json={"type": "sleep", "project_id": pid})
    assert job.status_code in (200, 201, 202), job.text
    job_id = job.json()["id"]

    connector = client.post(
        "/api/connectors",
        json={
            "name": "files",
            "kind": "server_files",
            "config": {"path": "d.csv"},
            "project_id": pid,
        },
    )
    assert connector.status_code == 201, connector.text
    connector_id = connector.json()["id"]

    assert project_id_of(engine, datasets, dataset_id) == pid
    assert project_id_of(engine, jobs, job_id) == pid
    assert project_id_of(engine, connectors, connector_id) == pid

    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 404
