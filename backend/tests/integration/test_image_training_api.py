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

from conftest import project_of  # noqa: E402
from mltp.datasets.service import DatasetService  # noqa: E402
from mltp.jobs.service import JobService  # noqa: E402
from mltp.jobs.worker import Worker  # noqa: E402
from mltp.main import create_app  # noqa: E402
from mltp.settings import Settings  # noqa: E402
from mltp.training.bundle import file_sha256  # noqa: E402
from mltp.training.errors import TrainError  # noqa: E402
from mltp.vision import runtime  # noqa: E402

COLORS = {"blue": (20, 40, 220), "green": (30, 200, 40), "red": (220, 30, 30)}
FAST = {
    "pretrained": False,
    "epochs": 2,
    "batch_size": 8,
    "img_size": 64,
}  # 64 is the catalog minimum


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


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.05)
    raise AssertionError("jobs did not finish")


def png(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), color).save(buffer, format="PNG")
    return buffer.getvalue()


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def image_dataset(client: TestClient, settings: Settings, archive: Path, name: str = "pics") -> int:
    engine = client.app.state.engine  # type: ignore[attr-defined]
    dataset_id, version_id = DatasetService(engine).create_upload(
        name=name,
        original_filename="images.zip",
        source_bytes=1,
        raw_path="",
        encoding_choice="auto",
        project_id=project_of(client),
        kind="image",
    )
    JobService(engine).enqueue(
        "ingest_images",
        {"version_id": version_id, "source": {"kind": "zip", "path": str(archive)}},
        project_id=project_of(client),
    )
    run_jobs(client, settings)
    return dataset_id


@pytest.fixture
def labeled_id(client: TestClient, settings: Settings, tmp_path: Path) -> int:
    files = {
        f"{label}/{n}.png": png(tuple(min(255, c + n) for c in color))  # type: ignore[arg-type]
        for label, color in COLORS.items()
        for n in range(12)
    }
    return image_dataset(client, settings, make_zip(tmp_path / "labeled.zip", files))


@pytest.fixture
def flat_id(client: TestClient, settings: Settings, tmp_path: Path) -> int:
    files = {f"{n}.png": png((n * 10, 20, 30)) for n in range(4)}
    return image_dataset(client, settings, make_zip(tmp_path / "flat.zip", files), "flat")


@pytest.fixture
def table_id(client: TestClient, settings: Settings) -> int:
    csv = "x,label\n" + "".join(f"{i},{'a' if i % 2 else 'b'}\n" for i in range(40))
    response = client.post(
        "/api/datasets/upload",
        params={"filename": "t.csv", "project_id": project_of(client)},
        content=csv.encode(),
    )
    assert response.status_code == 202
    run_jobs(client, settings)
    return int(response.json()["dataset_id"])


def start(client: TestClient, dataset_id: int, **body: Any) -> Any:
    payload = {"dataset_id": dataset_id, "target": "label", "model": "custom_cnn", **body}
    return client.post("/api/runs", json=payload)


def runs_total(client: TestClient) -> int:
    return int(client.get("/api/runs").json()["total"])


# ---- catalog and system ----------------------------------------------------------------------


def test_models_endpoint_lists_the_five_image_models(client: TestClient) -> None:
    models = client.get("/api/training/models", params={"task": "image_classification"}).json()

    assert {m["id"] for m in models} == {
        "mobilenet_v2",
        "resnet18",
        "resnet50",
        "efficientnet_b0",
        "custom_cnn",
    }


def test_system_endpoint_reports_torch(client: TestClient) -> None:
    body = client.get("/api/training/system").json()

    assert body["torch"]["version"]
    assert body["torchvision"]


# ---- a run from request to result ------------------------------------------------------------


def test_an_image_run_is_trained_scored_and_saved(
    client: TestClient, settings: Settings, labeled_id: int
) -> None:
    created = start(client, labeled_id, params=FAST, seed=5)

    assert created.status_code == 202
    ids = created.json()
    assert ids["task"] == "image_classification" and ids["task_guessed"] is False
    queued = client.get(f"/api/runs/{ids['run_id']}").json()
    assert queued["status"] == "queued"
    assert queued["target"] == "label" and queued["features"] == []
    assert queued["params"]["epochs"] == 2 and queued["seed"] == 5

    run_jobs(client, settings)

    run = client.get(f"/api/runs/{ids['run_id']}").json()
    assert run["status"] == "succeeded", run["error_code"]
    assert run["task"] == "image_classification"
    assert "accuracy" in run["metrics"]
    assert len(run["report"]["history"]) == 2
    model_file = settings.runs_dir / str(ids["run_id"]) / "model.pt"
    assert model_file.is_file()
    assert file_sha256(model_file) == run["model_info"]["sha256"]
    experiment = client.get(f"/api/experiments/{ids['experiment_id']}").json()
    assert experiment["target"] == "label"


def test_a_queued_image_run_can_be_cancelled_through_its_job(
    client: TestClient, settings: Settings, labeled_id: int
) -> None:
    created = start(client, labeled_id, params=FAST).json()

    assert client.post(f"/api/jobs/{created['job_id']}/cancel").status_code in (200, 202)
    run_jobs(client, settings)

    run = client.get(f"/api/runs/{created['run_id']}").json()
    assert run["status"] == "cancelled"
    assert run["metrics"] is None
    assert not (settings.runs_dir / str(created["run_id"]) / "model.pt").exists()


# ---- refused before anything is queued -------------------------------------------------------


def test_an_unlabeled_dataset_is_refused(client: TestClient, flat_id: int) -> None:
    response = start(client, flat_id, params=FAST)

    assert response.status_code == 422
    assert response.json()["code"] == "training.dataset_unlabeled"
    assert runs_total(client) == 0


def test_a_tabular_model_on_an_image_dataset_is_refused(
    client: TestClient, labeled_id: int
) -> None:
    response = start(client, labeled_id, model="random_forest")

    assert response.status_code == 409
    assert response.json()["code"] == "training.model_not_for_dataset"
    assert runs_total(client) == 0


def test_an_image_model_on_a_table_is_refused(client: TestClient, table_id: int) -> None:
    response = start(client, table_id, model="custom_cnn")

    assert response.status_code == 409
    assert response.json()["code"] == "training.model_not_for_dataset"
    assert runs_total(client) == 0


def test_pretrained_without_weights_is_refused_with_the_command(
    client: TestClient, labeled_id: int
) -> None:
    response = start(client, labeled_id, model="resnet18", params={"pretrained": True})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "training.pretrained_missing"
    assert body["params"]["model"] == "resnet18"
    assert "download_pretrained" in body["params"]["command"]
    assert runs_total(client) == 0


def test_a_missing_torch_is_refused(
    client: TestClient, labeled_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing() -> None:
        raise TrainError("training.library_missing", {"library": "torch"}, "no torch")

    monkeypatch.setattr(runtime, "require_torch", missing)

    response = start(client, labeled_id, params=FAST)

    assert response.status_code == 422
    assert response.json()["code"] == "training.library_missing"
    assert runs_total(client) == 0
