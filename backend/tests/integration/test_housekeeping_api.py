import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from conftest import project_of
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

CSV = "id,x,label\n" + "".join(f"{i},{i % 9},{'a' if i % 9 > 4 else 'b'}\n" for i in range(1, 201))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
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
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


def make_dataset(client: TestClient, settings: Settings) -> int:
    response = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    )
    run_jobs(client, settings)
    return int(response.json()["dataset_id"])


def train(client: TestClient, settings: Settings, dataset_id: int, **body: Any) -> dict[str, Any]:
    created = client.post(
        "/api/runs",
        json={
            "dataset_id": dataset_id,
            "target": "label",
            "model": "decision_tree",
            "features": ["x"],
            **body,
        },
    ).json()
    run_jobs(client, settings)
    return dict(created)


def test_deleting_a_run_removes_its_model_and_its_predictions(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = make_dataset(client, settings)
    keep = train(client, settings, dataset_id)
    gone = train(client, settings, dataset_id, model="random_forest", params={"n_estimators": 10})
    batch = client.post(
        f"/api/models/{gone['run_id']}/predict-batch", json={"dataset_id": dataset_id}
    ).json()
    run_jobs(client, settings)
    model = settings.runs_dir / str(gone["run_id"])
    result = settings.predictions_dir / f"{batch['job_id']}.csv"
    assert model.is_dir() and result.is_file()

    assert client.delete(f"/api/runs/{gone['run_id']}").status_code == 204

    assert client.get(f"/api/runs/{gone['run_id']}").status_code == 404
    assert not model.exists() and not result.exists()
    assert client.get(f"/api/predictions/{batch['job_id']}/download").status_code == 409
    assert client.get(f"/api/runs/{keep['run_id']}").json()["status"] == "succeeded"
    assert (settings.runs_dir / str(keep["run_id"])).is_dir()
    assert client.delete(f"/api/runs/{gone['run_id']}").status_code == 404


def test_a_run_that_is_still_waiting_cannot_be_deleted(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = make_dataset(client, settings)
    waiting = client.post(
        "/api/runs",
        json={"dataset_id": dataset_id, "target": "label", "model": "decision_tree"},
    ).json()

    refused = client.delete(f"/api/runs/{waiting['run_id']}")

    assert refused.status_code == 409
    assert refused.json()["code"] == "training.run_in_use"
    assert client.get(f"/api/runs/{waiting['run_id']}").status_code == 200


def test_deleting_an_experiment_removes_all_its_runs(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = make_dataset(client, settings)
    first = train(client, settings, dataset_id)
    second = train(client, settings, dataset_id, model="random_forest", params={"n_estimators": 10})

    assert client.delete(f"/api/experiments/{first['experiment_id']}").status_code == 204

    assert client.get(f"/api/experiments/{first['experiment_id']}").status_code == 404
    for run in (first, second):
        assert client.get(f"/api/runs/{run['run_id']}").status_code == 404
        assert not (settings.runs_dir / str(run["run_id"])).exists()
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 200  # the data stays
    assert client.delete("/api/experiments/999").status_code == 404


def test_deleting_a_dataset_removes_versions_files_experiments_and_models(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = make_dataset(client, settings)
    other = make_dataset(client, settings)
    run = train(client, settings, dataset_id)
    connector = client.post(
        "/api/connectors",
        json={
            "name": "c",
            "kind": "server_files",
            "config": {"path": "x.csv"},
            "project_id": project_of(client),
        },
    )
    assert connector.status_code == 422  # no such file; the link is checked in the unit below
    folder = settings.datasets_dir / str(dataset_id)
    assert folder.is_dir()

    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204

    assert client.get(f"/api/datasets/{dataset_id}").status_code == 404
    assert not folder.exists()
    assert client.get(f"/api/runs/{run['run_id']}").status_code == 404
    assert not (settings.runs_dir / str(run["run_id"])).exists()
    assert client.get(f"/api/experiments/{run['experiment_id']}").status_code == 404
    assert client.get(f"/api/datasets/{other}").status_code == 200
    assert (settings.datasets_dir / str(other)).is_dir()
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 404


def test_a_dataset_that_is_still_being_imported_cannot_be_deleted(client: TestClient) -> None:
    uploaded = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    ).json()  # the worker has not run

    refused = client.delete(f"/api/datasets/{uploaded['dataset_id']}")

    assert refused.status_code == 409
    assert refused.json()["code"] == "dataset.in_use"


def test_a_connector_forgets_a_dataset_that_was_deleted(
    client: TestClient, settings: Settings
) -> None:
    folder = settings.data_dir / "files"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "d.csv").write_text(CSV)
    connector = client.post(
        "/api/connectors",
        json={
            "name": "c",
            "kind": "server_files",
            "config": {"path": "d.csv"},
            "project_id": project_of(client),
        },
    ).json()
    started = client.post(f"/api/connectors/{connector['id']}/fetch").json()
    run_jobs(client, settings)
    assert client.get(f"/api/connectors/{connector['id']}").json()["dataset_id"] is not None

    assert client.delete(f"/api/datasets/{started['dataset_id']}").status_code == 204

    assert client.get(f"/api/connectors/{connector['id']}").json()["dataset_id"] is None
    again = client.post(f"/api/connectors/{connector['id']}/fetch")
    run_jobs(client, settings)
    assert again.status_code == 202  # a fresh dataset is made
    assert again.json()["version"] == 1
