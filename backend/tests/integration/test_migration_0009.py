"""Migration 0009 (datasets.kind, wider runs.task) on a database that already holds data."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from mltp.core.db import make_engine
from mltp.core.migrate import MIGRATIONS_DIR

NOW = datetime(2024, 1, 1, 12, 0, 0)


def _config(engine: Engine) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["engine"] = engine
    return config


def _seed_0008(engine: Engine) -> int:
    """A project with one dataset, at the columns that exist at revision 0008."""
    with engine.begin() as conn:
        project_id = conn.execute(
            text("INSERT INTO projects (name, name_key, created_at) VALUES ('P', 'p', :now)"),
            {"now": NOW},
        ).lastrowid
        conn.execute(
            text(
                "INSERT INTO datasets (name, created_by, created_at, project_id) "
                "VALUES ('iris', 'alice', :now, :pid)"
            ),
            {"now": NOW, "pid": project_id},
        )
    return int(project_id)


def _insert_dataset(engine: Engine, project_id: int, kind: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO datasets (name, created_at, project_id, kind) "
                "VALUES ('d', :now, :pid, :kind)"
            ),
            {"now": NOW, "pid": project_id, "kind": kind},
        )


def _kinds(engine: Engine) -> list[str]:
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT kind FROM datasets ORDER BY id")).scalars().all()
    return list(rows)


def _version(engine: Engine) -> object:
    with engine.connect() as conn:
        return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


@pytest.fixture
def raw_engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(tmp_path / "metadata.db")
    yield engine
    engine.dispose()


def test_upgrade_marks_existing_datasets_as_table(raw_engine: Engine) -> None:
    command.upgrade(_config(raw_engine), "0008")
    _seed_0008(raw_engine)

    command.upgrade(_config(raw_engine), "0009")

    assert _kinds(raw_engine) == ["table"]


def test_kind_accepts_image_and_rejects_other_values(raw_engine: Engine) -> None:
    command.upgrade(_config(raw_engine), "0008")
    project_id = _seed_0008(raw_engine)
    command.upgrade(_config(raw_engine), "0009")

    _insert_dataset(raw_engine, project_id, "image")
    with pytest.raises(IntegrityError):
        _insert_dataset(raw_engine, project_id, "video")

    assert _kinds(raw_engine) == ["table", "image"]


def test_kind_defaults_to_table_when_omitted(raw_engine: Engine) -> None:
    command.upgrade(_config(raw_engine), "0009")
    with raw_engine.begin() as conn:
        pid = conn.execute(
            text("INSERT INTO projects (name, name_key, created_at) VALUES ('P', 'p', :now)"),
            {"now": NOW},
        ).lastrowid
        conn.execute(
            text("INSERT INTO datasets (name, created_at, project_id) VALUES ('d', :now, :pid)"),
            {"now": NOW, "pid": pid},
        )

    assert _kinds(raw_engine) == ["table"]


def test_downgrade_then_upgrade_again_keeps_data(raw_engine: Engine) -> None:
    command.upgrade(_config(raw_engine), "0008")
    _seed_0008(raw_engine)
    command.upgrade(_config(raw_engine), "0009")

    command.downgrade(_config(raw_engine), "0008")

    assert _version(raw_engine) == "0008"
    with raw_engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM datasets")).scalar_one() == 1
        columns = [row[1] for row in conn.execute(text("PRAGMA table_info(datasets)"))]
    assert "kind" not in columns

    command.upgrade(_config(raw_engine), "0009")

    assert _version(raw_engine) == "0009"
    assert _kinds(raw_engine) == ["table"]
