"""Who may do what with datasets, with logins on: a viewer reads, an editor changes, someone who
is not in the project cannot even tell the dataset exists."""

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

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
CSV = "id,name,temp\n" + "".join(f"{i},item {i % 4},{i * 1.5}\n" for i in range(1, 41))
RECIPE = {
    "recipe": {"steps": [{"op": "filter", "conditions": [{"column": "id", "op": "not_null"}]}]}
}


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
    """A project with an editor (who uploads), a viewer and an outsider, and one ready dataset."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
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

        project = self.owner.post("/api/projects", json={"name": "Alpha"})
        assert project.status_code == 201, project.text
        self.project_id: int = project.json()["id"]
        for name, role in (("edda", "editor"), ("vera", "viewer")):
            added = self.owner.post(
                f"/api/projects/{self.project_id}/members",
                json={"user_id": ids[name], "role": role},
            )
            assert added.status_code == 201, added.text

        uploaded = self.upload(self.editor, self.project_id)
        assert uploaded.status_code == 202, uploaded.text
        self.dataset_id: int = uploaded.json()["dataset_id"]
        run_jobs(client, settings)

    def upload(self, who: TestClient, project_id: int | None = None) -> Any:
        params: dict[str, Any] = {"filename": "d.csv"}
        if project_id is not None:
            params["project_id"] = project_id
        return who.post("/api/datasets/upload", params=params, content=CSV.encode())

    @property
    def version_url(self) -> str:
        return f"/api/datasets/{self.dataset_id}/versions/1"


@pytest.fixture
def world(client: TestClient, settings: Settings) -> World:
    return World(client, settings)


def test_a_viewer_can_read_the_dataset_its_rows_and_its_profile(world: World) -> None:
    assert world.viewer.get(f"/api/datasets/{world.dataset_id}").status_code == 200
    rows = world.viewer.get(f"{world.version_url}/rows")
    assert rows.status_code == 200 and rows.json()["total"] == 40
    profile = world.viewer.get(f"{world.version_url}/profile")
    assert profile.status_code == 200 and profile.json()["status"] == "ready"
    listed = world.viewer.get("/api/datasets", params={"project_id": world.project_id}).json()
    assert [d["id"] for d in listed["items"]] == [world.dataset_id]
    assert listed["items"][0]["project_id"] == world.project_id


def test_a_viewer_cannot_upload_prepare_or_run_the_profile_again(world: World) -> None:
    refused = [
        world.upload(world.viewer, world.project_id),
        world.viewer.post(f"{world.version_url}/profile"),
        world.viewer.post(f"{world.version_url}/prepare/preview", json=RECIPE),
        world.viewer.post(f"{world.version_url}/prepare", json=RECIPE),
    ]

    for response in refused:
        assert response.status_code == 403, response.text
        assert response.json()["code"] == "auth.forbidden"
    assert len(world.viewer.get("/api/datasets").json()["items"]) == 1


def test_an_editor_can_upload_and_prepare(world: World) -> None:
    assert world.editor.post(f"{world.version_url}/prepare/preview", json=RECIPE).status_code == 200
    assert world.editor.post(f"{world.version_url}/prepare", json=RECIPE).status_code == 202


def test_someone_outside_the_project_is_told_the_dataset_does_not_exist(world: World) -> None:
    urls = [
        f"/api/datasets/{world.dataset_id}",
        f"{world.version_url}/rows",
        f"{world.version_url}/profile",
    ]
    for url in urls:
        response = world.outsider.get(url)
        assert response.status_code == 404, url
        assert response.json()["code"] == "dataset.not_found"
    for response in (
        world.outsider.post(f"{world.version_url}/profile"),
        world.outsider.post(f"{world.version_url}/prepare/preview", json=RECIPE),
        world.outsider.post(f"{world.version_url}/prepare", json=RECIPE),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "dataset.not_found"


def test_someone_outside_the_project_sees_empty_lists_and_cannot_upload(world: World) -> None:
    assert world.outsider.get("/api/datasets").json() == {"items": [], "total": 0}
    asked = world.outsider.get("/api/datasets", params={"project_id": world.project_id})
    assert asked.json() == {"items": [], "total": 0}
    assert world.outsider.get("/api/datasets/recipes").json() == []
    response = world.upload(world.outsider, world.project_id)
    assert response.status_code == 404
    assert response.json()["code"] == "project.not_found"


def test_an_upload_without_a_project_is_refused(world: World) -> None:
    response = world.upload(world.editor)

    assert response.status_code == 422
    assert response.json()["code"] == "project.required"
