"""Run Alembic migrations from code, so the API and the worker can both bring the schema up."""

import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"


def upgrade_schema(engine: Engine, attempts: int = 5) -> None:
    """Upgrade to the latest revision.

    The API and the worker may start at the same moment and race to create the version table;
    the loser retries and finds the work already done.
    """
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["engine"] = engine
    for attempt in range(1, attempts + 1):
        try:
            command.upgrade(config, "head")
            return
        except OperationalError:
            if attempt == attempts:
                raise
            time.sleep(0.5 * attempt)
