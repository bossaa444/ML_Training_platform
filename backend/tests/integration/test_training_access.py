"""Who may see and start training, with logins on: a viewer reads, an editor queues runs, someone
who is not in the project sees nothing and cannot tell the experiment or run exists."""

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings
from mltp.training.service import TrainingService

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
CSV = "id,x,label\n" + "".join(f"{i},{i * 1.5},{'a' if i % 2 else 'b'}\n" for i in range(1, 41))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        auth_enabled=True,
        session_hours=2,
        login_max_failures=50,
        login_window_minutes=15,
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        gpu="off",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def import_dataset(client: TestClient, settings: Settings) -> None:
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


def session_of(app_client: TestClient, name: str) -> TestClient:
    other = TestClient(app_client.app)
    response = other.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return other


class World:
    """A project with an editor, a viewer and an outsider; one ready dataset with an experiment
    and a run that were written straight into the database."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})
        assert made.status_code == 201
        ids: dict[str, int] = {}
        for name in ("olga", "edda", "vera", "nora"):
            user = client.post("/api/users", json={"username": name, "password": PASSWORD})
            assert user.status_code == 201, user.text
            ids[name] = user.json()["id"]
        owner = session_of(client, "olga")
        self.editor = session_of(client, "edda")
        self.viewer = session_of(client, "vera")
        self.outsider = session_of(client, "nora")

        project = owner.post("/api/projects", json={"name": "Alpha"})
        assert project.status_code == 201, project.text
        self.project_id: int = project.json()["id"]
        for name, role in (("edda", "editor"), ("vera", "viewer")):
            added = owner.post(
                f"/api/projects/{self.project_id}/members",
                json={"user_id": ids[name], "role": role},
            )
            assert added.status_code == 201, added.text

        uploaded = self.editor.post(
            "/api/datasets/upload",
            params={"filename": "d.csv", "project_id": self.project_id},
            content=CSV.encode(),
        )
        assert uploaded.status_code == 202, uploaded.text
        self.dataset_id: int = uploaded.json()["dataset_id"]
        import_dataset(client, settings)

        training = TrainingService(client.app.state.engine)  # type: ignore[attr-defined]
        self.experiment_id = training.experiment_for(self.dataset_id, "label", "d · label")
        self.run_id = training.create_run(
            experiment_id=self.experiment_id,
            dataset_version=1,
            model_id="random_forest",
            task="classification",
            task_guessed=False,
            target="label",
            features=["id", "x"],
            params={},
            test_size=0.2,
            seed=1,
            use_gpu=False,
        )

    def start(self, who: TestClient, **body: Any) -> Any:
        payload = {
            "dataset_id": self.dataset_id,
            "target": "label",
            "model": "random_forest",
            "params": {"n_estimators": 10},
            **body,
        }
        return who.post("/api/runs", json=payload)


@pytest.fixture
def world(client: TestClient, settings: Settings) -> World:
    return World(client, settings)


def test_a_viewer_can_list_and_read_experiments_and_runs(world: World) -> None:
    experiments = world.viewer.get("/api/experiments", params={"project_id": world.project_id})
    assert [e["id"] for e in experiments.json()["items"]] == [world.experiment_id]
    assert experiments.json()["items"][0]["project_id"] == world.project_id
    runs = world.viewer.get("/api/runs").json()
    assert [r["id"] for r in runs["items"]] == [world.run_id]
    assert runs["items"][0]["project_id"] == world.project_id

    assert world.viewer.get(f"/api/experiments/{world.experiment_id}").status_code == 200
    assert world.viewer.get(f"/api/runs/{world.run_id}").status_code == 200
    suggest = world.viewer.post(
        "/api/training/suggest-task", json={"dataset_id": world.dataset_id, "target": "label"}
    )
    assert suggest.status_code == 200, suggest.text


def test_a_viewer_cannot_queue_a_run(world: World) -> None:
    response = world.start(world.viewer)

    assert response.status_code == 403
    assert response.json()["code"] == "auth.forbidden"
    assert world.viewer.get("/api/runs").json()["total"] == 1


def test_an_editor_can_queue_a_run(world: World) -> None:
    response = world.start(world.editor)

    assert response.status_code == 202, response.text
    assert world.editor.get("/api/runs").json()["total"] == 2


def test_someone_outside_the_project_sees_nothing_of_it(world: World) -> None:
    assert world.outsider.get("/api/experiments").json() == {"items": [], "total": 0}
    assert world.outsider.get("/api/runs").json() == {"items": [], "total": 0}
    asked = world.outsider.get("/api/runs", params={"project_id": world.project_id})
    assert asked.json() == {"items": [], "total": 0}

    experiment = world.outsider.get(f"/api/experiments/{world.experiment_id}")
    assert experiment.status_code == 404
    assert experiment.json()["code"] == "training.experiment_not_found"
    run = world.outsider.get(f"/api/runs/{world.run_id}")
    assert run.status_code == 404
    assert run.json()["code"] == "training.run_not_found"


def test_someone_outside_the_project_cannot_start_a_run_or_ask_about_the_dataset(
    world: World,
) -> None:
    unknown = world.start(world.outsider, dataset_id=9999)
    refused = world.start(world.outsider)

    assert refused.status_code == unknown.status_code == 404
    assert refused.json()["code"] == unknown.json()["code"] == "dataset.not_found"
    suggest = world.outsider.post(
        "/api/training/suggest-task", json={"dataset_id": world.dataset_id, "target": "label"}
    )
    assert suggest.status_code == 404
    assert suggest.json()["code"] == "dataset.not_found"


def test_the_catalog_and_system_stay_open_to_anyone_logged_in(world: World) -> None:
    assert world.outsider.get("/api/training/models").status_code == 200
    assert world.outsider.get("/api/training/system").status_code == 200
    recommended = world.outsider.post("/api/training/recommend", json={"rows": 100})
    assert recommended.status_code == 200
