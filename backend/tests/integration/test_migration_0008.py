"""Migration 0008 (roles and projects) on a database that already holds data."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text

from mltp.core.db import make_engine
from mltp.core.migrate import MIGRATIONS_DIR, upgrade_schema

NOW = datetime(2024, 1, 1, 12, 0, 0)
USERS = ("alice", "bob", "carol")


def _config(engine: Engine) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["engine"] = engine
    return config


def _seed_0007(engine: Engine) -> None:
    """Insert rows with the columns that exist at revision 0007."""
    with engine.begin() as conn:
        for name in USERS:
            conn.execute(
                text(
                    "INSERT INTO users (username, username_key, password_hash, created_at) "
                    "VALUES (:name, :name, 'x', :now)"
                ),
                {"name": name, "now": NOW},
            )
        conn.execute(
            text(
                "INSERT INTO datasets (name, created_by, created_at) VALUES ('iris', 'alice', :now)"
            ),
            {"now": NOW},
        )
        conn.execute(
            text(
                "INSERT INTO connectors (name, kind, config, created_by, created_at) "
                "VALUES ('pg', 'postgres', '{}', 'alice', :now)"
            ),
            {"now": NOW},
        )
        conn.execute(
            text(
                "INSERT INTO jobs (type, params, status, created_by, created_at, updated_at) "
                "VALUES ('profile', '{}', 'queued', 'alice', :now, :now)"
            ),
            {"now": NOW},
        )


def _scalar(engine: Engine, sql: str) -> object:
    with engine.connect() as conn:
        return conn.execute(text(sql)).scalar_one()


def _check_migrated(engine: Engine) -> None:
    with engine.connect() as conn:
        projects = conn.execute(text("SELECT id, name FROM projects")).all()
        assert [p.name for p in projects] == ["Default"]
        default_id = projects[0].id

        roles = conn.execute(text("SELECT role FROM users")).scalars().all()
        assert len(roles) == len(USERS)
        assert set(roles) == {"admin"}

        members = conn.execute(
            text(
                "SELECT u.username, m.role FROM project_members m "
                "JOIN users u ON u.id = m.user_id WHERE m.project_id = :pid"
            ),
            {"pid": default_id},
        ).all()
        assert sorted(m.username for m in members) == sorted(USERS)
        assert {m.role for m in members} == {"owner"}

        for table in ("datasets", "connectors", "jobs"):
            ids = conn.execute(text(f"SELECT project_id FROM {table}")).scalars().all()  # noqa: S608
            assert ids == [default_id], table


@pytest.fixture
def raw_engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(tmp_path / "metadata.db")
    yield engine
    engine.dispose()


def test_upgrade_moves_existing_data_into_default_project(raw_engine: Engine) -> None:
    command.upgrade(_config(raw_engine), "0007")
    _seed_0007(raw_engine)

    command.upgrade(_config(raw_engine), "0008")

    _check_migrated(raw_engine)


def test_upgrade_of_empty_database_creates_no_default_project(raw_engine: Engine) -> None:
    upgrade_schema(raw_engine)

    assert _scalar(raw_engine, "SELECT COUNT(*) FROM projects") == 0
    assert _scalar(raw_engine, "SELECT COUNT(*) FROM project_members") == 0


def test_downgrade_then_upgrade_again_keeps_data(raw_engine: Engine) -> None:
    command.upgrade(_config(raw_engine), "0007")
    _seed_0007(raw_engine)
    command.upgrade(_config(raw_engine), "0008")

    command.downgrade(_config(raw_engine), "0007")

    for table, expected in (("users", len(USERS)), ("datasets", 1), ("connectors", 1), ("jobs", 1)):
        assert _scalar(raw_engine, f"SELECT COUNT(*) FROM {table}") == expected  # noqa: S608
    assert _scalar(raw_engine, "SELECT version_num FROM alembic_version") == "0007"

    command.upgrade(_config(raw_engine), "0008")

    assert _scalar(raw_engine, "SELECT version_num FROM alembic_version") == "0008"
    _check_migrated(raw_engine)
