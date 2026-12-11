"""Who may do what with connectors, with logins on: a viewer reads, an editor changes, someone who
is not in the project cannot even tell the connector exists."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from mltp.main import create_app
from mltp.settings import Settings

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
CSV = "id,name\n" + "".join(f"{i},item {i}\n" for i in range(1, 11))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    files = tmp_path / "files"
    files.mkdir()
    (files / "d.csv").write_text(CSV)
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        files_dirs=[files],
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


def session_of(app_client: TestClient, name: str) -> TestClient:
    other = TestClient(app_client.app)
    response = other.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return other


def body(project_id: int | None) -> dict[str, Any]:
    made: dict[str, Any] = {
        "name": "files",
        "kind": "server_files",
        "config": {"path": "d.csv"},
    }
    if project_id is not None:
        made["project_id"] = project_id
    return made


class World:
    """A project with an editor (who makes a connector), a viewer and an outsider."""

    def __init__(self, client: TestClient) -> None:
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

        created = self.editor.post("/api/connectors", json=body(self.project_id))
        assert created.status_code == 201, created.text
        assert created.json()["project_id"] == self.project_id
        self.connector_id: int = created.json()["id"]

    @property
    def url(self) -> str:
        return f"/api/connectors/{self.connector_id}"


@pytest.fixture
def world(client: TestClient) -> World:
    return World(client)


def test_a_viewer_can_list_and_read_the_connector(world: World) -> None:
    assert world.viewer.get(world.url).status_code == 200
    listed = world.viewer.get("/api/connectors", params={"project_id": world.project_id}).json()
    assert [c["id"] for c in listed["items"]] == [world.connector_id]
    assert world.viewer.get("/api/connectors").json()["total"] == 1


def test_a_viewer_cannot_create_delete_test_or_fetch(world: World) -> None:
    refused = [
        world.viewer.post("/api/connectors", json=body(world.project_id)),
        world.viewer.delete(world.url),
        world.viewer.post(f"{world.url}/test"),
        world.viewer.post(f"{world.url}/fetch"),
    ]

    for response in refused:
        assert response.status_code == 403, response.text
        assert response.json()["code"] == "auth.forbidden"
    assert world.viewer.get("/api/connectors").json()["total"] == 1


def test_an_editor_can_test_fetch_and_delete(world: World) -> None:
    assert world.editor.post(f"{world.url}/test").status_code == 200
    fetched = world.editor.post(f"{world.url}/fetch")
    assert fetched.status_code == 202, fetched.text
    dataset = world.editor.get(f"/api/datasets/{fetched.json()['dataset_id']}").json()
    assert dataset["project_id"] == world.project_id
    assert world.editor.delete(world.url).status_code == 204


def test_someone_outside_the_project_is_told_the_connector_does_not_exist(world: World) -> None:
    for response in (
        world.outsider.get(world.url),
        world.outsider.delete(world.url),
        world.outsider.post(f"{world.url}/test"),
        world.outsider.post(f"{world.url}/fetch"),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "connector.not_found"


def test_someone_outside_the_project_sees_empty_lists_and_cannot_create(world: World) -> None:
    assert world.outsider.get("/api/connectors").json() == {"items": [], "total": 0}
    asked = world.outsider.get("/api/connectors", params={"project_id": world.project_id})
    assert asked.json() == {"items": [], "total": 0}
    response = world.outsider.post("/api/connectors", json=body(world.project_id))
    assert response.status_code == 404
    assert response.json()["code"] == "project.not_found"


def test_server_files_are_for_people_who_can_edit_somewhere(world: World) -> None:
    assert world.editor.get("/api/connectors/server-files").status_code == 200
    for who in (world.viewer, world.outsider):
        response = who.get("/api/connectors/server-files")
        assert response.status_code == 403
        assert response.json()["code"] == "auth.forbidden"


def test_a_connector_without_a_project_is_refused(world: World) -> None:
    response = world.editor.post("/api/connectors", json=body(None))

    assert response.status_code == 422
    assert response.json()["code"] == "project.required"
