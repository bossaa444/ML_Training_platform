"""Who may use an image model, with logins on: a viewer reads and classifies one image but cannot
start a batch; someone outside the project cannot tell that anything exists."""

import io
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("torchvision")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from mltp.datasets.service import DatasetService  # noqa: E402
from mltp.jobs.service import JobService  # noqa: E402
from mltp.jobs.worker import Worker  # noqa: E402
from mltp.main import create_app  # noqa: E402
from mltp.settings import Settings  # noqa: E402

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
COLORS = {"blue": (20, 40, 220), "red": (220, 30, 30)}
FAST = {"pretrained": False, "epochs": 1, "batch_size": 8, "img_size": 64}


def png(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), color).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    root = tmp_path_factory.mktemp("image_access")
    return Settings(
        data_dir=root / "data",
        frontend_dir=root / "none",
        auth_enabled=True,
        session_hours=2,
        login_max_failures=50,
        login_window_minutes=15,
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        image_workers=0,
        gpu="off",
        pretrained_dir=root / "pretrained",
    )


@pytest.fixture(scope="module")
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.05)
    raise AssertionError("jobs did not finish")


def session_of(app_client: TestClient, name: str) -> TestClient:
    other = TestClient(app_client.app)
    response = other.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return other


class World:
    """A project with an owner, an editor, a viewer and an outsider; one image dataset, one
    trained image model and one finished batch prediction."""

    def __init__(self, client: TestClient, settings: Settings, folder: Path) -> None:
        made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})
        assert made.status_code == 201
        ids: dict[str, int] = {}
        for name in ("olga", "edda", "vera", "nora"):
            user = client.post("/api/users", json={"username": name, "password": PASSWORD})
            assert user.status_code == 201, user.text
            ids[name] = user.json()["id"]
        self.owner = session_of(client, "olga")
        self.editor = session_of(client, "edda")
        self.viewer = session_of(client, "vera")
        self.outsider = session_of(client, "nora")

        project = self.owner.post("/api/projects", json={"name": "Pictures"})
        assert project.status_code == 201, project.text
        self.project_id: int = project.json()["id"]
        for name, role in (("edda", "editor"), ("vera", "viewer")):
            added = self.owner.post(
                f"/api/projects/{self.project_id}/members",
                json={"user_id": ids[name], "role": role},
            )
            assert added.status_code == 201, added.text

        archive = folder / "pics.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for label, color in COLORS.items():
                for n in range(4):
                    zf.writestr(f"{label}/{n}.png", png(tuple(min(255, c + n) for c in color)))  # type: ignore[arg-type]
        engine = client.app.state.engine  # type: ignore[attr-defined]
        self.dataset_id, version_id = DatasetService(engine).create_upload(
            name="pics",
            original_filename="pics.zip",
            source_bytes=1,
            raw_path="",
            encoding_choice="auto",
            project_id=self.project_id,
            kind="image",
        )
        JobService(engine).enqueue(
            "ingest_images",
            {"version_id": version_id, "source": {"kind": "zip", "path": str(archive)}},
            project_id=self.project_id,
        )
        run_jobs(client, settings)

        created = self.editor.post(
            "/api/runs",
            json={
                "dataset_id": self.dataset_id,
                "target": "label",
                "model": "custom_cnn",
                "params": FAST,
            },
        )
        assert created.status_code == 202, created.text
        self.run_id = int(created.json()["run_id"])
        run_jobs(client, settings)

        batch = self.editor.post(
            f"/api/models/{self.run_id}/predict-batch", json={"dataset_id": self.dataset_id}
        )
        assert batch.status_code == 202, batch.text
        self.job_id: int = batch.json()["job_id"]
        run_jobs(client, settings)


@pytest.fixture(scope="module")
def world(
    client: TestClient, settings: Settings, tmp_path_factory: pytest.TempPathFactory
) -> World:
    return World(client, settings, tmp_path_factory.mktemp("zips"))


def test_the_setup_trained_a_model_and_finished_a_batch(world: World) -> None:
    job = world.editor.get(f"/api/jobs/{world.job_id}").json()

    assert job["status"] == "succeeded", job
    assert job["project_id"] == world.project_id
    assert job["type"] == "batch_predict_images"


def test_a_viewer_reads_classifies_and_downloads_but_cannot_start_a_batch(world: World) -> None:
    viewer, run_id = world.viewer, world.run_id

    info = viewer.get(f"/api/models/{run_id}")
    assert info.status_code == 200 and info.json()["kind"] == "image"
    scored = viewer.post(f"/api/models/{run_id}/predict-image", content=png(COLORS["red"]))
    assert scored.status_code == 200, scored.text
    assert viewer.get(f"/api/models/{run_id}/download").status_code == 200
    assert viewer.get(f"/api/predictions/{world.job_id}/download").status_code == 200

    batch = viewer.post(
        f"/api/models/{run_id}/predict-batch", json={"dataset_id": world.dataset_id}
    )
    assert batch.status_code == 403
    assert batch.json()["code"] == "auth.forbidden"


def test_an_owner_and_an_editor_can_classify_and_start_a_batch(world: World) -> None:
    for person in (world.owner, world.editor):
        scored = person.post(
            f"/api/models/{world.run_id}/predict-image",
            params={"top_k": 2},
            content=png(COLORS["blue"]),
        )
        assert scored.status_code == 200 and len(scored.json()["top"]) == 2
        batch = person.post(
            f"/api/models/{world.run_id}/predict-batch", json={"dataset_id": world.dataset_id}
        )
        assert batch.status_code == 202, batch.text


def test_someone_outside_the_project_gets_the_same_answer_as_for_an_unknown_id(
    world: World,
) -> None:
    outsider = world.outsider
    missing = 99999
    cases: list[tuple[str, str, dict[str, object]]] = [
        ("get", "/api/models/{}", {}),
        ("post", "/api/models/{}/predict-image", {"content": png(COLORS["red"])}),
        ("get", "/api/models/{}/download", {}),
        ("post", "/api/models/{}/predict-batch", {"json": {"dataset_id": world.dataset_id}}),
    ]
    for method, template, kwargs in cases:
        real = getattr(outsider, method)(template.format(world.run_id), **kwargs)
        unknown = getattr(outsider, method)(template.format(missing), **kwargs)
        assert real.status_code == unknown.status_code == 404, template
        assert real.json()["code"] == unknown.json()["code"] == "training.run_not_found"

    real = outsider.get(f"/api/predictions/{world.job_id}/download")
    unknown = outsider.get(f"/api/predictions/{missing}/download")
    assert real.status_code == unknown.status_code == 404
    assert real.json()["code"] == unknown.json()["code"] == "job.not_found"
