"""Who may use a model and delete things, with logins on: a viewer reads and scores a few rows but
cannot start a batch or delete; someone outside the project cannot tell anything exists."""

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
CSV = "id,x,label\n" + "".join(f"{i},{i % 9},{'a' if i % 9 > 4 else 'b'}\n" for i in range(1, 61))
ROW = {"id": 1, "x": 3}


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


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 60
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
    """A project with an editor, a viewer and an outsider; one dataset, one trained model and
    one finished batch prediction."""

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
        run_jobs(client, settings)
        self.run_id, self.experiment_id = self.train(client, settings)

        batch = self.editor.post(
            f"/api/models/{self.run_id}/predict-batch", json={"dataset_id": self.dataset_id}
        )
        assert batch.status_code == 202, batch.text
        self.job_id: int = batch.json()["job_id"]
        run_jobs(client, settings)

    def train(self, client: TestClient, settings: Settings) -> tuple[int, int]:
        created = self.editor.post(
            "/api/runs",
            json={
                "dataset_id": self.dataset_id,
                "target": "label",
                "model": "decision_tree",
                "features": ["id", "x"],
            },
        )
        assert created.status_code == 202, created.text
        run_jobs(client, settings)
        body = created.json()
        return int(body["run_id"]), int(body["experiment_id"])


@pytest.fixture
def world(client: TestClient, settings: Settings) -> World:
    return World(client, settings)


def test_a_viewer_reads_scores_and_downloads_but_cannot_start_a_batch(world: World) -> None:
    viewer, run_id = world.viewer, world.run_id

    assert viewer.get(f"/api/models/{run_id}").status_code == 200
    scored = viewer.post(f"/api/models/{run_id}/predict", json={"rows": [ROW]})
    assert scored.status_code == 200, scored.text
    assert viewer.get(f"/api/models/{run_id}/download").status_code == 200
    assert viewer.get(f"/api/predictions/{world.job_id}/download").status_code == 200

    batch = viewer.post(
        f"/api/models/{run_id}/predict-batch", json={"dataset_id": world.dataset_id}
    )
    assert batch.status_code == 403
    assert batch.json()["code"] == "auth.forbidden"


def test_a_batch_job_belongs_to_the_project_of_the_run(world: World) -> None:
    job = world.editor.get(f"/api/jobs/{world.job_id}").json()

    assert job["project_id"] == world.project_id


def test_a_viewer_cannot_delete_anything(world: World) -> None:
    viewer = world.viewer
    urls = [
        f"/api/runs/{world.run_id}",
        f"/api/experiments/{world.experiment_id}",
        f"/api/datasets/{world.dataset_id}",
    ]

    for url in urls:
        response = viewer.delete(url)
        assert response.status_code == 403, url
        assert response.json()["code"] == "auth.forbidden"
    assert world.editor.get(f"/api/runs/{world.run_id}").status_code == 200


def test_an_editor_can_delete_a_run(world: World) -> None:
    assert world.editor.delete(f"/api/runs/{world.run_id}").status_code == 204

    assert world.editor.get(f"/api/runs/{world.run_id}").status_code == 404


def test_an_editor_can_delete_an_experiment_and_a_dataset(world: World) -> None:
    assert world.editor.delete(f"/api/experiments/{world.experiment_id}").status_code == 204
    assert world.editor.delete(f"/api/datasets/{world.dataset_id}").status_code == 204


def test_someone_outside_the_project_gets_the_same_answer_as_for_an_unknown_id(
    world: World,
) -> None:
    outsider = world.outsider
    missing = 99999
    cases = [
        ("get", "/api/models/{}", None),
        ("post", "/api/models/{}/predict", {"rows": [ROW]}),
        ("get", "/api/models/{}/download", None),
        ("post", "/api/models/{}/predict-batch", {"dataset_id": world.dataset_id}),
        ("delete", "/api/runs/{}", None),
    ]
    for method, template, body in cases:
        kwargs = {} if body is None else {"json": body}
        real = getattr(outsider, method)(template.format(world.run_id), **kwargs)
        unknown = getattr(outsider, method)(template.format(missing), **kwargs)
        assert real.status_code == unknown.status_code == 404, template
        assert real.json()["code"] == unknown.json()["code"] == "training.run_not_found"

    real = outsider.get(f"/api/predictions/{world.job_id}/download")
    unknown = outsider.get(f"/api/predictions/{missing}/download")
    assert real.status_code == unknown.status_code == 404
    assert real.json()["code"] == unknown.json()["code"] == "job.not_found"

    for url, code in (
        (f"/api/experiments/{world.experiment_id}", "training.experiment_not_found"),
        (f"/api/datasets/{world.dataset_id}", "dataset.not_found"),
    ):
        real = outsider.delete(url)
        unknown = outsider.delete(url.rsplit("/", 1)[0] + f"/{missing}")
        assert real.status_code == unknown.status_code == 404, url
        assert real.json()["code"] == unknown.json()["code"] == code
