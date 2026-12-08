from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
)

metadata = MetaData()

# Mirrors migrations/versions/0001_create_jobs.py. The migration is the source of truth.
jobs = Table(
    "jobs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("type", String(64), nullable=False),
    Column("params", JSON, nullable=False),
    Column("status", String(16), nullable=False),
    Column("progress", Float, nullable=False, server_default="0"),
    Column("stage", String(128)),
    Column("log", Text, nullable=False, server_default=""),
    Column("error_code", String(64)),
    Column("error_detail", Text),
    Column("result", JSON(none_as_null=True)),
    Column("cancel_requested", Boolean, nullable=False, server_default="0"),
    Column("created_by", String(128)),
    Column("created_at", DateTime, nullable=False),
    Column("started_at", DateTime),
    Column("finished_at", DateTime),
    Column("updated_at", DateTime, nullable=False),
    Column("version", Integer, nullable=False, server_default="0"),
    Index("ix_jobs_status_id", "status", "id"),
)

QUEUED = "queued"
RUNNING = "running"
SUCCEEDED = "succeeded"
FAILED = "failed"
CANCELLED = "cancelled"

STATUSES = (QUEUED, RUNNING, SUCCEEDED, FAILED, CANCELLED)
TERMINAL = frozenset({SUCCEEDED, FAILED, CANCELLED})
