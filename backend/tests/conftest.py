import os
from collections.abc import Iterator
from pathlib import Path

import pytest

# Most tests are about something other than logging in, so they run with logins off. The tests of
# the login itself ask for it by building their settings with auth_enabled=True.
os.environ.setdefault("MLTP_AUTH_ENABLED", "false")
from sqlalchemy import Engine

from mltp.core.db import make_engine
from mltp.core.migrate import upgrade_schema
from mltp.jobs.service import JobService


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = make_engine(tmp_path / "metadata.db")
    upgrade_schema(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def service(engine: Engine) -> JobService:
    return JobService(engine)
