"""Accounts with roles: the first admin and ``Default`` project, the default role, who may add or
change accounts, disabling and enabling, and the last-admin guard.

Logins are on here (see ``test_auth_api.py``); ``tests/conftest.py`` turns them off elsewhere.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from mltp.access.tables import project_members, projects
from mltp.auth.tables import users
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


def login(client: TestClient, name: str, password: str = PASSWORD) -> Any:
    return client.post("/api/auth/login", json={"username": name, "password": password})


@pytest.fixture
def admin(client: TestClient) -> TestClient:
    made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})
    assert made.status_code == 201
    return client


def create(admin: TestClient, name: str, **extra: Any) -> dict[str, Any]:
    response = admin.post("/api/users", json={"username": name, "password": PASSWORD, **extra})
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def session_of(admin: TestClient, name: str) -> TestClient:
    """A separate client (its own cookie jar) logged in as ``name``."""
    other = TestClient(admin.app)
    assert login(other, name).status_code == 200
    return other


# ---- the first account -----------------------------------------------------------------------


def test_the_first_account_is_an_admin_and_owns_the_default_project(
    client: TestClient,
) -> None:
    made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})

    assert made.status_code == 201
    assert made.json()["role"] == "admin" and made.json()["disabled"] is False
    assert client.get("/api/auth/me").json()["role"] == "admin"
    engine = client.app.state.engine  # type: ignore[attr-defined]
    with engine.connect() as conn:
        rows = conn.execute(select(projects)).mappings().all()
        assert [r["name"] for r in rows] == ["Default"]
        members = conn.execute(
            select(project_members.c.user_id, project_members.c.role).where(
                project_members.c.project_id == rows[0]["id"]
            )
        ).all()
    assert members == [(made.json()["id"], "owner")]


# ---- who may add and change accounts ---------------------------------------------------------


def test_a_new_account_is_a_member_unless_an_admin_picks_another_role(admin: TestClient) -> None:
    plain = create(admin, "malee")
    chosen = create(admin, "boss2", role="admin")
    member = create(admin, "somsri", role="member")

    assert plain["role"] == "member" and plain["disabled"] is False
    assert chosen["role"] == "admin"
    assert member["role"] == "member"
    roles = {u["username"]: u["role"] for u in admin.get("/api/users").json()}
    assert roles == {"boss": "admin", "malee": "member", "boss2": "admin", "somsri": "member"}
    assert "password" not in admin.get("/api/users").text
    taken = admin.post("/api/users", json={"username": "MALEE", "password": PASSWORD})
    assert taken.status_code == 409 and taken.json()["code"] == "auth.username_taken"
    bad = admin.post("/api/users", json={"username": "x1", "password": PASSWORD, "role": "root"})
    assert bad.status_code == 422


def test_a_member_cannot_add_or_change_accounts(admin: TestClient) -> None:
    create(admin, "malee")
    other = create(admin, "somsri")
    member = session_of(admin, "malee")

    added = member.post("/api/users", json={"username": "new1", "password": PASSWORD})
    changed = member.patch(f"/api/users/{other['id']}", json={"role": "admin"})
    disabled = member.patch(f"/api/users/{other['id']}", json={"disabled": True})

    for response in (added, changed, disabled):
        assert response.status_code == 403
        assert response.json() == {"code": "auth.forbidden", "params": {}}
    assert [u["username"] for u in admin.get("/api/users").json()] == ["boss", "malee", "somsri"]
    assert admin.get("/api/users").json()[2]["role"] == "member"


def test_a_member_sees_only_the_short_form_of_the_user_list(admin: TestClient) -> None:
    create(admin, "malee")
    member = session_of(admin, "malee")

    listed = member.get("/api/users")

    assert listed.status_code == 200
    assert listed.json() == [
        {"id": 1, "username": "boss", "disabled": False},
        {"id": 2, "username": "malee", "disabled": False},
    ]


def test_nobody_logged_out_can_add_or_change_accounts(admin: TestClient) -> None:
    admin.post("/api/auth/logout")

    refused = admin.post("/api/users", json={"username": "a1", "password": PASSWORD})
    assert refused.status_code == 401
    assert admin.patch("/api/users/1", json={"role": "member"}).status_code == 401


def test_an_admin_can_change_a_role_and_the_next_request_sees_it(admin: TestClient) -> None:
    create(admin, "boss2", role="admin")
    second = session_of(admin, "boss2")
    first_new = second.post("/api/users", json={"username": "a1", "password": PASSWORD})
    assert first_new.status_code == 201

    demoted = admin.patch("/api/users/2", json={"role": "member"})

    assert demoted.status_code == 200 and demoted.json()["role"] == "member"
    # the same session, no new login
    refused = second.post("/api/users", json={"username": "a2", "password": PASSWORD})
    assert refused.status_code == 403 and refused.json()["code"] == "auth.forbidden"
    assert second.get("/api/auth/me").json()["role"] == "member"

    promoted = admin.patch("/api/users/2", json={"role": "admin"})

    assert promoted.json()["role"] == "admin"
    second_new = second.post("/api/users", json={"username": "a2", "password": PASSWORD})
    assert second_new.status_code == 201


def test_changing_an_unknown_account_is_not_found(admin: TestClient) -> None:
    response = admin.patch("/api/users/999", json={"role": "member"})

    assert response.status_code == 404 and response.json()["code"] == "users.not_found"


# ---- disabling and enabling ------------------------------------------------------------------


def test_a_disabled_account_loses_its_sessions_and_cannot_log_in(admin: TestClient) -> None:
    user = create(admin, "malee")
    member = session_of(admin, "malee")
    assert member.get("/api/datasets").status_code == 200

    done = admin.patch(f"/api/users/{user['id']}", json={"disabled": True})

    assert done.status_code == 200 and done.json()["disabled"] is True
    old = member.get("/api/datasets")
    assert old.status_code == 401 and old.json() == {"code": "auth.required", "params": {}}
    assert member.get("/api/auth/me").status_code == 401
    right = login(TestClient(admin.app), "malee")  # the right password
    assert right.status_code == 401
    assert right.json() == {"code": "auth.invalid_login", "params": {}}
    assert "set-cookie" not in right.headers
    listed = {u["username"]: u["disabled"] for u in admin.get("/api/users").json()}
    assert listed["malee"] is True


def test_an_enabled_account_can_log_in_again_and_keeps_its_role(admin: TestClient) -> None:
    user = create(admin, "boss2", role="admin")
    admin.patch(f"/api/users/{user['id']}", json={"disabled": True})

    back = admin.patch(f"/api/users/{user['id']}", json={"disabled": False})

    assert back.status_code == 200 and back.json()["disabled"] is False
    again = login(TestClient(admin.app), "boss2")
    assert again.status_code == 200 and again.json()["role"] == "admin"


def test_disabling_keeps_what_the_user_made(admin: TestClient) -> None:
    user = create(admin, "malee")
    engine = admin.app.state.engine  # type: ignore[attr-defined]
    with engine.begin() as conn:
        project_id = conn.execute(select(projects.c.id)).scalar_one()
        dataset_id = conn.execute(
            insert(datasets).values(
                name="d.csv",
                created_by="malee",
                created_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=1),
                project_id=project_id,
            )
        ).inserted_primary_key[0]

    admin.patch(f"/api/users/{user['id']}", json={"disabled": True})
    admin.patch(f"/api/users/{user['id']}", json={"disabled": False})

    with engine.connect() as conn:
        kept = conn.execute(
            select(datasets.c.created_by).where(datasets.c.id == dataset_id)
        ).scalar_one()
        account = conn.execute(
            select(users.c.username).where(users.c.id == user["id"])
        ).scalar_one()
    assert kept == "malee" and account == "malee"


# ---- the last admin --------------------------------------------------------------------------


def test_the_last_admin_cannot_be_demoted_or_disabled(admin: TestClient) -> None:
    demote = admin.patch("/api/users/1", json={"role": "member"})
    disable = admin.patch("/api/users/1", json={"disabled": True})
    both = admin.patch("/api/users/1", json={"role": "member", "disabled": True})

    for response in (demote, disable, both):
        assert response.status_code == 409
        assert response.json() == {"code": "users.last_admin", "params": {}}
    me = admin.get("/api/auth/me").json()
    assert me["role"] == "admin" and me["disabled"] is False


def test_an_admin_can_step_down_when_another_active_admin_exists(admin: TestClient) -> None:
    other = create(admin, "boss2", role="admin")

    assert admin.patch("/api/users/1", json={"role": "member"}).status_code == 200

    second = session_of(admin, "boss2")
    # boss2 is now the last active admin
    last = second.patch(f"/api/users/{other['id']}", json={"disabled": True})
    assert last.status_code == 409 and last.json()["code"] == "users.last_admin"


def test_a_disabled_admin_does_not_count_as_a_spare_admin(admin: TestClient) -> None:
    other = create(admin, "boss2", role="admin")
    admin.patch(f"/api/users/{other['id']}", json={"disabled": True})

    refused = admin.patch("/api/users/1", json={"role": "member"})

    assert refused.status_code == 409 and refused.json()["code"] == "users.last_admin"
