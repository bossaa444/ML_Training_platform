"""Projects and their members through the API: the creator becomes owner, deleting a project, adding
and removing members, who may manage members, and what a non-member is told.

Logins are on here (see ``test_accounts_api.py``); ``tests/conftest.py`` turns them off elsewhere.
Datasets are inserted with SQL because upload does not take a ``project_id`` yet.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, insert, select

from mltp.access.policy import ProjectRole
from mltp.access.projects import ProjectError, ProjectService
from mltp.access.tables import project_members, projects
from mltp.datasets.tables import datasets
from mltp.main import create_app
from mltp.settings import Settings

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests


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


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})
    assert made.status_code == 201
    return client


def create_user(admin: TestClient, name: str) -> dict[str, Any]:
    response = admin.post("/api/users", json={"username": name, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def session_of(admin: TestClient, name: str) -> TestClient:
    """A separate client (its own cookie jar) logged in as ``name``."""
    other = TestClient(admin.app)
    response = other.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return other


class World:
    """An owner who made the project, an editor, a viewer, a non-member and a disabled user."""

    def __init__(self, admin: TestClient) -> None:
        self.admin = admin
        self.engine: Engine = admin.app.state.engine  # type: ignore[attr-defined]
        self.ids = {n: create_user(admin, n)["id"] for n in ("olga", "edda", "vera", "nora", "dan")}
        self.owner = session_of(admin, "olga")
        self.editor = session_of(admin, "edda")
        self.viewer = session_of(admin, "vera")
        self.outsider = session_of(admin, "nora")

        made = self.owner.post("/api/projects", json={"name": "Alpha"})
        assert made.status_code == 201, made.text
        self.created = made.json()
        self.project_id: int = self.created["id"]
        for name, role in (("edda", "editor"), ("vera", "viewer")):
            added = self.owner.post(
                f"/api/projects/{self.project_id}/members",
                json={"user_id": self.ids[name], "role": role},
            )
            assert added.status_code == 201, added.text

        disabled = admin.patch(f"/api/users/{self.ids['dan']}", json={"disabled": True})
        assert disabled.status_code == 200

    @property
    def members_url(self) -> str:
        return f"/api/projects/{self.project_id}/members"

    def add_dataset(self, created_by: str) -> int:
        with self.engine.begin() as conn:
            pk = conn.execute(
                insert(datasets).values(
                    name="d.csv",
                    created_by=created_by,
                    created_at=datetime.now(UTC).replace(tzinfo=None),
                    project_id=self.project_id,
                )
            ).inserted_primary_key
        assert pk is not None
        return int(pk[0])

    def member_rows(self) -> list[tuple[int, str]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(project_members.c.user_id, project_members.c.role)
                .where(project_members.c.project_id == self.project_id)
                .order_by(project_members.c.user_id)
            ).all()
        return [(r[0], r[1]) for r in rows]


@pytest.fixture
def world(admin: TestClient) -> World:
    return World(admin)


# ---- creating a project (3.1) ----------------------------------------------------------------


def test_the_creator_becomes_the_owner(world: World) -> None:
    assert world.created["name"] == "Alpha" and world.created["role"] == "owner"
    assert (world.ids["olga"], "owner") in world.member_rows()
    listed = world.owner.get("/api/projects").json()
    assert {p["name"]: p["role"] for p in listed} == {"Alpha": "owner"}
    members = world.owner.get(world.members_url).json()
    assert {m["username"]: m["role"] for m in members} == {
        "olga": "owner",
        "edda": "editor",
        "vera": "viewer",
    }


def test_service_create_makes_the_creator_an_owner(world: World) -> None:
    service: ProjectService = world.admin.app.state.project_service  # type: ignore[attr-defined]

    made = service.create("Beta", world.ids["nora"], "nora")

    assert made["role"] == "owner"
    assert [m["username"] for m in service.members(made["id"])] == ["nora"]


# ---- deleting a project (3.7, 3.8) -----------------------------------------------------------


def test_deleting_a_project_that_still_has_a_dataset_is_refused(world: World) -> None:
    world.add_dataset("olga")

    refused = world.owner.delete(f"/api/projects/{world.project_id}")

    assert refused.status_code == 409
    assert refused.json()["code"] == "project.not_empty"
    assert refused.json()["params"]["datasets"] == 1
    assert world.owner.get(f"/api/projects/{world.project_id}").status_code == 200
    assert len(world.member_rows()) == 3


def test_deleting_an_empty_project_removes_it_and_its_members(world: World) -> None:
    gone = world.owner.delete(f"/api/projects/{world.project_id}")

    assert gone.status_code == 204
    assert world.member_rows() == []
    with world.engine.connect() as conn:
        assert (
            conn.execute(select(projects.c.id).where(projects.c.id == world.project_id)).first()
            is None
        )
    assert world.admin.get(f"/api/projects/{world.project_id}").status_code == 404
    assert world.owner.get("/api/projects").json() == []


# ---- adding members (4.2, 4.3) ---------------------------------------------------------------


def test_adding_an_existing_member_is_refused(world: World) -> None:
    again = world.owner.post(
        world.members_url, json={"user_id": world.ids["edda"], "role": "viewer"}
    )

    assert again.status_code == 409 and again.json()["code"] == "project.already_member"
    assert (world.ids["edda"], "editor") in world.member_rows()


def test_adding_a_disabled_user_is_not_found(world: World) -> None:
    added = world.owner.post(
        world.members_url, json={"user_id": world.ids["dan"], "role": "viewer"}
    )

    assert added.status_code == 404 and added.json()["code"] == "users.not_found"
    assert world.ids["dan"] not in [user_id for user_id, _ in world.member_rows()]


def test_adding_an_unknown_user_is_not_found(world: World) -> None:
    added = world.owner.post(world.members_url, json={"user_id": 9999, "role": "viewer"})

    assert added.status_code == 404 and added.json()["code"] == "users.not_found"


def test_the_owner_can_add_a_member_with_a_role(world: World) -> None:
    added = world.owner.post(
        world.members_url, json={"user_id": world.ids["nora"], "role": "editor"}
    )

    assert added.status_code == 201
    assert added.json() == {
        "user_id": world.ids["nora"],
        "username": "nora",
        "role": "editor",
        "disabled": False,
    }


def test_service_refuses_an_existing_member(world: World) -> None:
    service: ProjectService = world.admin.app.state.project_service  # type: ignore[attr-defined]

    with pytest.raises(ProjectError) as caught:
        service.add_member(world.project_id, world.ids["vera"], ProjectRole.EDITOR)

    assert caught.value.code == "project.already_member"


# ---- who may manage members (4.7) ------------------------------------------------------------


@pytest.mark.parametrize("who", ["editor", "viewer"])
def test_an_editor_and_a_viewer_cannot_change_members(world: World, who: str) -> None:
    caller: TestClient = getattr(world, who)
    before = world.member_rows()
    target = world.ids["vera"]

    added = caller.post(world.members_url, json={"user_id": world.ids["nora"], "role": "viewer"})
    changed = caller.patch(f"{world.members_url}/{target}", json={"role": "editor"})
    removed = caller.delete(f"{world.members_url}/{target}")

    for response in (added, changed, removed):
        assert response.status_code == 403
        assert response.json() == {"code": "auth.forbidden", "params": {}}
    assert world.member_rows() == before


# ---- what a non-member is told (3.1) ---------------------------------------------------------


def test_a_non_member_gets_project_not_found(world: World) -> None:
    for call in (
        world.outsider.get(f"/api/projects/{world.project_id}"),
        world.outsider.get(world.members_url),
        world.outsider.post(
            world.members_url, json={"user_id": world.ids["nora"], "role": "viewer"}
        ),
        world.outsider.delete(f"/api/projects/{world.project_id}"),
    ):
        assert call.status_code == 404
        assert call.json() == {"code": "project.not_found", "params": {"id": world.project_id}}
    assert world.outsider.get("/api/projects").json() == []


def test_a_member_sees_the_project_with_their_own_role(world: World) -> None:
    seen = world.viewer.get(f"/api/projects/{world.project_id}")

    assert seen.status_code == 200
    assert seen.json()["name"] == "Alpha" and seen.json()["role"] == "viewer"


# ---- removing a member (4.6) -----------------------------------------------------------------


def test_removing_a_member_keeps_the_datasets_they_created(world: World) -> None:
    dataset_id = world.add_dataset("edda")

    removed = world.owner.delete(f"{world.members_url}/{world.ids['edda']}")

    assert removed.status_code == 204
    assert world.ids["edda"] not in [user_id for user_id, _ in world.member_rows()]
    with world.engine.connect() as conn:
        row = conn.execute(
            select(datasets.c.created_by, datasets.c.project_id).where(datasets.c.id == dataset_id)
        ).one()
    assert row[0] == "edda" and row[1] == world.project_id
    # the removed user no longer sees the project
    assert world.editor.get(f"/api/projects/{world.project_id}").status_code == 404


def test_the_last_owner_cannot_be_removed(world: World) -> None:
    refused = world.owner.delete(f"{world.members_url}/{world.ids['olga']}")

    assert refused.status_code == 409 and refused.json()["code"] == "project.last_owner"
    assert (world.ids["olga"], "owner") in world.member_rows()
