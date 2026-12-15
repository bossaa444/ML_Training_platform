"""Deleting image data, refusing while a job needs it, and cleaning up after a dead worker."""

import io
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("torch")
pytest.importorskip("torchvision")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from sqlalchemy import select  # noqa: E402

from conftest import project_of  # noqa: E402
from mltp.jobs.service import JobService  # noqa: E402
from mltp.jobs.worker import Worker  # noqa: E402
from mltp.main import create_app  # noqa: E402
from mltp.settings import Settings  # noqa: E402
from mltp.training.tables import runs  # noqa: E402

COLORS = {"blue": (20, 40, 220), "red": (220, 30, 30)}
FAST = {"pretrained": False, "epochs": 1, "batch_size": 8, "img_size": 64}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        image_workers=0,
        gpu="off",
        pretrained_dir=tmp_path / "pretrained",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def worker_of(client: TestClient, settings: Settings) -> Worker:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    return Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)


def run_jobs(client: TestClient, settings: Settings) -> None:
    worker = worker_of(client, settings)
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        worker.run_once()
        summary = worker.service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.05)
    raise AssertionError("jobs did not finish")


def png(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), color).save(buffer, format="PNG")
    return buffer.getvalue()


def zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for label, color in COLORS.items():
            for n in range(4):
                shade = tuple(min(255, c + n) for c in color)
                zf.writestr(f"{label}/{n}.png", png(shade))  # type: ignore[arg-type]
    return buffer.getvalue()


def upload(client: TestClient) -> dict[str, Any]:
    response = client.post(
        "/api/datasets/upload-images",
        params={"filename": "pics.zip", "project_id": project_of(client)},
        content=zip_bytes(),
    )
    assert response.status_code == 202, response.text
    return dict(response.json())


def image_dataset(client: TestClient, settings: Settings) -> int:
    dataset_id = int(upload(client)["dataset_id"])
    run_jobs(client, settings)
    return dataset_id


def start_run(client: TestClient, dataset_id: int) -> dict[str, Any]:
    response = client.post(
        "/api/runs",
        json={"dataset_id": dataset_id, "target": "label", "model": "custom_cnn", "params": FAST},
    )
    assert response.status_code == 202, response.text
    return dict(response.json())


def trained_run(client: TestClient, settings: Settings, dataset_id: int) -> dict[str, Any]:
    created = start_run(client, dataset_id)
    run_jobs(client, settings)
    assert client.get(f"/api/runs/{created['run_id']}").json()["status"] == "succeeded"
    return created


def predict(client: TestClient, run_id: int, dataset_id: int) -> int:
    response = client.post(f"/api/models/{run_id}/predict-batch", json={"dataset_id": dataset_id})
    assert response.status_code == 202, response.text
    return int(response.json()["job_id"])


def raw_status(client: TestClient, run_id: int) -> str:
    engine = client.app.state.engine  # type: ignore[attr-defined]
    with engine.connect() as conn:
        return str(conn.execute(select(runs.c.status).where(runs.c.id == run_id)).scalar_one())


# ---- deleting ---------------------------------------------------------------------------


def test_deleting_an_image_dataset_removes_everything_made_from_it(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = image_dataset(client, settings)
    other = image_dataset(client, settings)
    run = trained_run(client, settings, dataset_id)
    job_id = predict(client, run["run_id"], dataset_id)
    run_jobs(client, settings)
    folder = settings.datasets_dir / str(dataset_id)
    model = settings.runs_dir / str(run["run_id"]) / "model.pt"
    result = settings.predictions_dir / f"{job_id}.csv"
    assert (folder / "v1" / "images").is_dir() and (folder / "v1" / "data.parquet").is_file()
    assert model.is_file() and result.is_file()

    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204

    assert not folder.exists()
    assert not model.parent.exists() and not result.exists()
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 404
    assert client.get(f"/api/runs/{run['run_id']}").status_code == 404
    assert client.get(f"/api/experiments/{run['experiment_id']}").status_code == 404
    assert (settings.datasets_dir / str(other) / "v1" / "images").is_dir()


def test_deleting_an_image_run_removes_its_model_and_predictions_only(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = image_dataset(client, settings)
    keep = trained_run(client, settings, dataset_id)
    gone = trained_run(client, settings, dataset_id)
    keep_job = predict(client, keep["run_id"], dataset_id)
    gone_job = predict(client, gone["run_id"], dataset_id)
    run_jobs(client, settings)
    gone_dir = settings.runs_dir / str(gone["run_id"])
    assert (gone_dir / "model.pt").is_file()
    assert (settings.predictions_dir / f"{gone_job}.csv").is_file()

    assert client.delete(f"/api/runs/{gone['run_id']}").status_code == 204

    assert not gone_dir.exists()
    assert not (settings.predictions_dir / f"{gone_job}.csv").exists()
    assert (settings.runs_dir / str(keep["run_id"]) / "model.pt").is_file()
    assert (settings.predictions_dir / f"{keep_job}.csv").is_file()
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 200
    assert (settings.datasets_dir / str(dataset_id) / "v1" / "images").is_dir()


def test_deleting_an_image_experiment_removes_its_runs_but_not_the_images(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = image_dataset(client, settings)
    run = trained_run(client, settings, dataset_id)

    assert client.delete(f"/api/experiments/{run['experiment_id']}").status_code == 204

    assert not (settings.runs_dir / str(run["run_id"])).exists()
    assert client.get(f"/api/runs/{run['run_id']}").status_code == 404
    assert (settings.datasets_dir / str(dataset_id) / "v1" / "images").is_dir()


# ---- refused while a job needs the data -------------------------------------------------


def test_a_dataset_being_imported_cannot_be_deleted_until_the_job_is_done(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = int(upload(client)["dataset_id"])  # queued: the worker has not run

    queued = client.delete(f"/api/datasets/{dataset_id}")
    assert queued.status_code == 409 and queued.json()["code"] == "dataset.in_use"

    worker_of(client, settings).service.claim(limit=1)  # running
    running = client.delete(f"/api/datasets/{dataset_id}")
    assert running.status_code == 409 and running.json()["code"] == "dataset.in_use"
    assert client.get(f"/api/datasets/{dataset_id}").status_code == 200


def test_a_run_and_its_dataset_cannot_be_deleted_while_training_is_queued_or_running(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = image_dataset(client, settings)
    created = start_run(client, dataset_id)  # train_image queued
    run_id = created["run_id"]

    for _ in range(2):  # queued, then running
        run = client.delete(f"/api/runs/{run_id}")
        assert (run.status_code, run.json()["code"]) == (409, "training.run_in_use")
        experiment = client.delete(f"/api/experiments/{created['experiment_id']}")
        assert (experiment.status_code, experiment.json()["code"]) == (409, "training.run_in_use")
        dataset = client.delete(f"/api/datasets/{dataset_id}")
        assert (dataset.status_code, dataset.json()["code"]) == (409, "dataset.in_use")
        worker_of(client, settings).service.claim(limit=1)

    assert (settings.datasets_dir / str(dataset_id)).is_dir()


def test_a_run_and_its_dataset_cannot_be_deleted_while_a_batch_prediction_is_active(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = image_dataset(client, settings)
    run = trained_run(client, settings, dataset_id)
    job_id = predict(client, run["run_id"], dataset_id)  # batch_predict_images queued

    for _ in range(2):  # queued, then running
        refused_run = client.delete(f"/api/runs/{run['run_id']}")
        assert (refused_run.status_code, refused_run.json()["code"]) == (
            409,
            "training.run_in_use",
        )
        refused_dataset = client.delete(f"/api/datasets/{dataset_id}")
        assert (refused_dataset.status_code, refused_dataset.json()["code"]) == (
            409,
            "dataset.in_use",
        )
        worker_of(client, settings).service.claim(limit=1)
    assert (settings.runs_dir / str(run["run_id"]) / "model.pt").is_file()

    worker_of(client, settings).service.recover_stale()  # the "running" job is now failed

    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "failed"
    assert client.delete(f"/api/runs/{run['run_id']}").status_code == 204


# ---- a worker that died -----------------------------------------------------------------


def test_a_version_left_processing_is_failed_and_its_partial_files_removed(
    client: TestClient, settings: Settings
) -> None:
    ids = upload(client)
    dataset_id = ids["dataset_id"]
    worker = worker_of(client, settings)
    worker.service.claim(limit=1)  # the ingest is "running"; its worker is about to be killed
    version_dir = settings.datasets_dir / str(dataset_id) / "v1"
    (version_dir / "images" / "0").mkdir(parents=True)
    (version_dir / "images" / "0" / "1.png").write_bytes(png(COLORS["blue"]))
    (version_dir / "data.parquet").write_bytes(b"half written")
    assert list(settings.uploads_dir.glob("*.zip"))

    assert worker.recover() == 1  # what a worker does when it starts

    version = client.get(f"/api/datasets/{dataset_id}").json()["versions"][0]
    assert (version["status"], version["error_code"]) == ("failed", "job.worker_restarted")
    assert not version_dir.exists()
    assert not list(settings.uploads_dir.glob("*.zip"))
    assert client.delete(f"/api/datasets/{dataset_id}").status_code == 204  # no longer "in use"


def test_a_run_left_running_is_failed_and_its_partial_output_removed(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = image_dataset(client, settings)
    created = start_run(client, dataset_id)
    run_id = created["run_id"]
    worker = worker_of(client, settings)
    worker.service.claim(limit=1)
    out = settings.runs_dir / str(run_id)
    out.mkdir(parents=True)
    (out / "model.pt").write_bytes(b"half written")
    assert raw_status(client, run_id) == "queued"

    assert worker.recover() == 1

    run = client.get(f"/api/runs/{run_id}").json()
    assert (run["status"], run["error_code"]) == ("failed", "job.worker_restarted")
    assert raw_status(client, run_id) == "failed"
    assert not out.exists()
    assert (settings.datasets_dir / str(dataset_id) / "v1" / "images").is_dir()
    assert worker.recover() == 0  # nothing left to do the second time


def test_recovery_leaves_a_finished_image_dataset_and_run_alone(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = image_dataset(client, settings)
    run = trained_run(client, settings, dataset_id)

    assert worker_of(client, settings).recover() == 0

    assert (settings.datasets_dir / str(dataset_id) / "v1" / "images").is_dir()
    assert (settings.runs_dir / str(run["run_id"]) / "model.pt").is_file()
    assert raw_status(client, run["run_id"]) == "succeeded"
