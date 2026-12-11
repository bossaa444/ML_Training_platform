import hashlib
import re
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from conftest import project_of
from mltp.auth.middleware import COOKIE, PUBLIC
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
CSV = "id,x,label\n" + "".join(f"{i},{i % 7},{'a' if i % 7 > 3 else 'b'}\n" for i in range(1, 121))


class Clock:
    """A clock the tests can move forward, so waiting out a lock or a session takes no time."""

    def __init__(self) -> None:
        self.now = datetime.now(UTC).replace(tzinfo=None)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        auth_enabled=True,
        session_hours=2,
        login_max_failures=5,
        login_window_minutes=15,
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        gpu="off",
    )


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(settings: Settings, clock: Clock) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        client.app.state.auth_service._now = clock  # type: ignore[attr-defined]
        yield client


def setup_user(client: TestClient, name: str = "somchai", password: str = PASSWORD) -> Any:
    return client.post("/api/auth/setup", json={"username": name, "password": password})


def login(client: TestClient, name: str, password: str = PASSWORD) -> Any:
    return client.post("/api/auth/login", json={"username": name, "password": password})


@pytest.fixture
def user(client: TestClient) -> TestClient:
    assert setup_user(client).status_code == 201
    return client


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


# ---- nothing works without a login -----------------------------------------------------------


def test_every_api_route_needs_a_login_except_the_ones_that_start_one(client: TestClient) -> None:
    # the routes as the API describes itself, so none can be left out by accident
    paths = client.app.openapi()["paths"]  # type: ignore[attr-defined]
    checked = 0
    for template, methods in paths.items():
        if not template.startswith("/api") or template in PUBLIC:
            continue
        path = re.sub(r"\{[^}]+\}", "1", template)
        for method in methods:
            response = client.request(method.upper(), path)
            assert response.status_code == 401, (method, template, response.status_code)
            assert response.json() == {"code": "auth.required", "params": {}}
            checked += 1
    assert checked > 30  # the whole API was walked, not a few of it

    assert client.get("/api/health").status_code == 200
    assert client.get("/api/auth/status").status_code == 200


def test_a_broken_or_foreign_cookie_is_just_no_login(client: TestClient) -> None:
    for header in ("mltp_session=nonsense", "mltp_session", "\x00;;=", f"{COOKIE}={'x' * 5000}"):
        response = client.get("/api/datasets", headers={"Cookie": header})
        assert response.status_code == 401


# ---- the first account -----------------------------------------------------------------------


def test_the_first_account_is_made_at_installation_and_only_then(client: TestClient) -> None:
    before = client.get("/api/auth/status").json()
    assert before == {"enabled": True, "setup_required": True, "user": None}

    made = setup_user(client)

    assert made.status_code == 201
    assert made.json()["username"] == "somchai"
    after = client.get("/api/auth/status").json()
    assert after["setup_required"] is False and after["user"]["username"] == "somchai"
    again = client.post("/api/auth/setup", json={"username": "other", "password": PASSWORD})
    assert again.status_code == 409 and again.json()["code"] == "auth.setup_done"


@pytest.mark.parametrize(
    ("name", "password", "code"),
    [
        ("somchai", "short", "auth.password_too_short"),
        ("some chai", PASSWORD, "auth.username_invalid"),
        ("<script>", PASSWORD, "auth.username_invalid"),
        ("x" * 65, PASSWORD, "auth.username_invalid"),
        ("somchai", "x" * 201, "auth.password_too_long"),
    ],
)
def test_weak_passwords_and_odd_names_are_refused(
    client: TestClient, name: str, password: str, code: str
) -> None:
    response = setup_user(client, name, password)

    assert response.status_code == 422 and response.json()["code"] == code
    assert client.get("/api/auth/status").json()["setup_required"] is True


def test_thai_and_chinese_names_are_fine(client: TestClient) -> None:
    assert setup_user(client, "สมชาย").status_code == 201
    assert login(client, "สมชาย").status_code == 200


# ---- logging in and out ----------------------------------------------------------------------


def test_the_cookie_cannot_be_read_by_scripts_or_sent_from_other_sites(
    client: TestClient,
) -> None:
    response = setup_user(client)

    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert "Secure" not in cookie  # this request was plain http
    assert "Max-Age=7200" in cookie  # two hours, as set


def test_the_cookie_is_marked_secure_behind_https(client: TestClient, settings: Settings) -> None:
    response = client.post(
        "/api/auth/setup",
        json={"username": "somchai", "password": PASSWORD},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert "Secure" in response.headers["set-cookie"]

    always = Settings.model_validate(
        {
            **settings.model_dump(),
            "cookie_secure": "always",
            "data_dir": settings.data_dir.parent / "other",
        }
    )
    with TestClient(create_app(always)) as other:
        made = other.post("/api/auth/setup", json={"username": "a1", "password": PASSWORD})
        assert "Secure" in made.headers["set-cookie"]


def test_a_logged_in_user_can_use_the_api_and_logging_out_ends_it(user: TestClient) -> None:
    assert user.get("/api/datasets").status_code == 200
    assert user.get("/api/auth/me").json()["username"] == "somchai"

    assert user.post("/api/auth/logout").status_code == 204

    assert user.get("/api/datasets").status_code == 401
    assert user.get("/api/auth/me").status_code == 401
    assert user.post("/api/auth/logout").status_code == 204  # again, with nothing to end


def test_a_wrong_user_and_a_wrong_password_look_the_same(user: TestClient) -> None:
    user.post("/api/auth/logout")

    wrong_password = login(user, "somchai", "not the password")
    wrong_user = login(user, "nobody", PASSWORD)

    assert wrong_password.status_code == wrong_user.status_code == 401
    assert (
        wrong_password.json() == wrong_user.json() == {"code": "auth.invalid_login", "params": {}}
    )
    assert "set-cookie" not in wrong_password.headers


def test_user_names_do_not_depend_on_capital_letters(user: TestClient) -> None:
    user.post("/api/auth/logout")

    assert login(user, "SomChai").status_code == 200


def test_passwords_are_hashed_and_only_a_fingerprint_of_the_session_is_kept(
    user: TestClient, settings: Settings
) -> None:
    token = user.cookies[COOKIE]
    engine = user.app.state.engine  # type: ignore[attr-defined]

    with engine.connect() as connection:
        stored = connection.execute(text("SELECT password_hash FROM users")).scalar_one()
        sessions = connection.execute(text("SELECT token_hash FROM sessions")).scalars().all()

    assert stored.startswith("$argon2") and PASSWORD not in stored
    assert sessions == [hashlib.sha256(token.encode()).hexdigest()]
    assert token not in sessions


def test_a_session_ends_after_the_time_that_was_set(user: TestClient, clock: Clock) -> None:
    clock.advance(hours=1, minutes=59)
    assert user.get("/api/datasets").status_code == 200

    clock.advance(minutes=2)

    assert user.get("/api/datasets").status_code == 401
    assert user.get("/api/auth/status").json()["user"] is None


# ---- guessing passwords ----------------------------------------------------------------------


def test_too_many_wrong_passwords_lock_the_account_for_a_while(
    user: TestClient, clock: Clock
) -> None:
    user.post("/api/auth/logout")
    for _ in range(5):
        assert login(user, "somchai", "wrong wrong wrong").status_code == 401

    locked = login(user, "somchai", PASSWORD)  # even the right password has to wait

    assert locked.status_code == 429
    assert locked.json()["code"] == "auth.too_many_attempts"
    wait = locked.json()["params"]["retry_seconds"]
    assert 800 <= wait <= 910  # about the 15 minutes that were set
    assert locked.headers["retry-after"] == str(wait)

    clock.advance(minutes=14)
    assert login(user, "somchai", PASSWORD).status_code == 429
    clock.advance(minutes=2)
    assert login(user, "somchai", PASSWORD).status_code == 200


def test_a_good_login_clears_the_count(user: TestClient) -> None:
    user.post("/api/auth/logout")
    for _ in range(4):
        login(user, "somchai", "wrong wrong wrong")
    assert login(user, "somchai", PASSWORD).status_code == 200
    user.post("/api/auth/logout")

    for _ in range(4):
        assert login(user, "somchai", "wrong wrong wrong").status_code == 401

    assert login(user, "somchai", PASSWORD).status_code == 200  # not locked: the count started over


def test_guessing_many_names_from_one_address_is_stopped_too(user: TestClient) -> None:
    user.post("/api/auth/logout")
    results = [login(user, f"guess{i}", "wrong wrong wrong").status_code for i in range(25)]

    assert results[:20] == [401] * 20
    assert set(results[20:]) == {429}
    assert login(user, "somchai", PASSWORD).status_code == 429


# ---- more accounts ---------------------------------------------------------------------------


def test_an_admin_can_add_another_and_nobody_sees_a_password(user: TestClient) -> None:
    made = user.post("/api/users", json={"username": "malee", "password": PASSWORD})
    listed = user.get("/api/users")

    assert made.status_code == 201
    assert made.json()["role"] == "member" and made.json()["disabled"] is False
    assert [u["username"] for u in listed.json()] == ["somchai", "malee"]
    assert "password" not in listed.text and "argon2" not in listed.text
    taken = user.post("/api/users", json={"username": "MALEE", "password": PASSWORD})
    assert taken.status_code == 409 and taken.json()["code"] == "auth.username_taken"
    user.post("/api/auth/logout")
    assert login(user, "malee").status_code == 200


def test_changing_a_password_ends_every_login_of_that_account(
    user: TestClient, settings: Settings
) -> None:
    with TestClient(user.app) as second:
        assert login(second, "somchai").status_code == 200
        bad = user.post("/api/auth/password", json={"current": "not it", "new": "a brand new one"})
        assert bad.status_code == 403 and bad.json()["code"] == "auth.wrong_password"
        weak = user.post("/api/auth/password", json={"current": PASSWORD, "new": "short"})
        assert weak.status_code == 422

        done = user.post("/api/auth/password", json={"current": PASSWORD, "new": "a brand new one"})

        assert done.status_code == 204
        assert user.get("/api/datasets").status_code == 401
        assert second.get("/api/datasets").status_code == 401
    assert login(user, "somchai").status_code == 401
    assert login(user, "somchai", "a brand new one").status_code == 200


# ---- who did what ----------------------------------------------------------------------------


def test_the_name_of_the_user_is_kept_with_what_they_start(
    user: TestClient, settings: Settings
) -> None:
    malee = user.post("/api/users", json={"username": "malee", "password": PASSWORD}).json()
    added = user.post(
        f"/api/projects/{project_of(user)}/members",
        json={"user_id": malee["id"], "role": "editor"},
    )
    assert added.status_code == 201
    uploaded = user.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(user)},
        content=CSV.encode(),
    )
    assert uploaded.status_code == 202
    run_jobs(user, settings)
    user.post("/api/auth/logout")
    login(user, "malee")

    started = user.post(
        "/api/runs",
        json={
            "dataset_id": uploaded.json()["dataset_id"],
            "target": "label",
            "model": "decision_tree",
            "features": ["x"],
        },
    ).json()
    run_jobs(user, settings)

    dataset = user.get(f"/api/datasets/{uploaded.json()['dataset_id']}").json()
    assert dataset["created_by"] == "somchai"
    run = user.get(f"/api/runs/{started['run_id']}").json()
    assert run["created_by"] == "malee" and run["status"] == "succeeded"
    jobs = {j["id"]: j for j in user.get("/api/jobs", params={"limit": 50}).json()["items"]}
    assert jobs[uploaded.json()["job_id"]]["created_by"] == "somchai"
    assert jobs[started["job_id"]]["created_by"] == "malee"
    profile = next(j for j in jobs.values() if j["type"] == "profile_dataset")
    assert profile["created_by"] == "somchai"  # a job queued by a job keeps the same owner
    assert user.get("/api/experiments").json()["items"][0]["created_by"] == "malee"


# ---- logins switched off ---------------------------------------------------------------------


def test_with_logins_off_everything_is_open_and_the_page_is_told_so(
    tmp_path: Path, settings: Settings
) -> None:
    off = Settings.model_validate({**settings.model_dump(), "auth_enabled": False})
    with TestClient(create_app(off)) as client:
        assert client.get("/api/auth/status").json() == {
            "enabled": False,
            "setup_required": False,
            "user": None,
        }
        assert client.get("/api/datasets").status_code == 200
        refused = login(client, "somchai")
        assert refused.status_code == 409 and refused.json()["code"] == "auth.disabled"
        assert client.get("/api/users").status_code == 409
