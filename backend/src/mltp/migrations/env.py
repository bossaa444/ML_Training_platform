"""Alembic environment. The engine is handed in by ``mltp.core.migrate.upgrade_schema``."""

from alembic import context
from sqlalchemy import Engine

config = context.config
engine: Engine = config.attributes["engine"]

with engine.connect() as connection:
    # Batch table rebuilds (migration 0008) drop and recreate parent tables. With foreign keys
    # enforced that would cascade into child rows. The pragma only works outside a transaction,
    # so it is set here, before Alembic opens one, and restored afterwards.
    connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    try:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()
    finally:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
