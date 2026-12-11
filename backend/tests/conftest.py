import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Most tests are about something other than logging in, so they run with logins off. The tests of
# the login itself ask for it by building their settings with auth_enabled=True.
os.environ.setdefault("MLTP_AUTH_ENABLED", "false")
from sqlalchemy import Engine, insert, select

from mltp.access.tables import project_members, projects
from mltp.core.db import make_engine
from mltp.core.migrate import upgrade_schema
from mltp.jobs.service import JobService


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(tmp_path / "metadata.db")
    upgrade_schema(engine)
    yield engine
    engine.dispose()


def make_project(engine: Engine, name: str = "P", owner_user_id: int | None = None) -> int:
    """Insert a project (and an owner membership if ``owner_user_id`` is given); return its id.
    A project of that name (case-insensitive) that already exists is returned as it is.

    With logins off the caller is an admin, so tests need no membership. Pass any engine, for
    example ``client.app.state.engine``.
    """
    now = datetime.now(UTC).replace(tzinfo=None)
    with engine.begin() as conn:
        existing = conn.execute(
            select(projects.c.id).where(projects.c.name_key == name.casefold())
        ).scalar_one_or_none()
        if existing is not None:  # same name, same project: helpers may call this again
            return int(existing)
        key = conn.execute(
            insert(projects).values(
                name=name, name_key=name.casefold(), created_by=None, created_at=now
            )
        ).inserted_primary_key
        assert key is not None
        project_id = int(key[0])
        if owner_user_id is not None:
            conn.execute(
                insert(project_members).values(
                    project_id=project_id, user_id=owner_user_id, role="owner", added_at=now
                )
            )
    return project_id


def project_of(client: TestClient, name: str = "P") -> int:
    """The project ``name`` in the database behind ``client`` (made if it is not there yet)."""
    return make_project(client.app.state.engine, name)  # type: ignore[attr-defined,no-any-return]


@pytest.fixture
def project(client: TestClient) -> int:
    """A project in the database of the test file's ``client`` fixture."""
    return project_of(client)


@pytest.fixture
def service(engine: Engine) -> JobService:
    return JobService(engine)
