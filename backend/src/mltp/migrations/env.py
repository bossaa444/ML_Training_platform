"""Alembic environment. The engine is handed in by ``mltp.core.migrate.upgrade_schema``."""

from alembic import context
from sqlalchemy import Engine

config = context.config
engine: Engine = config.attributes["engine"]

with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=None)
    with context.begin_transaction():
        context.run_migrations()
