from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)

metadata = MetaData()

# Mirrors migrations/versions/0005_create_training.py. The migration is the source of truth.
experiments = Table(
    "experiments",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(255), nullable=False),
    Column("dataset_id", Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
    Column("target", String(512), nullable=False),
    Column("created_by", String(128)),
    Column("created_at", DateTime, nullable=False),
    UniqueConstraint("dataset_id", "target", name="uq_experiment_dataset_target"),
)

runs = Table(
    "runs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column(
        "experiment_id", Integer, ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False
    ),
    Column("dataset_version", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("model_id", String(64), nullable=False),
    Column("task", String(32), nullable=False),
    Column("task_guessed", Boolean, nullable=False),
    Column("target", String(512), nullable=False),
    Column("features", JSON, nullable=False),
    Column("params", JSON, nullable=False),
    Column("test_size", Float, nullable=False),
    Column("seed", Integer, nullable=False),
    Column("use_gpu", Boolean, nullable=False),
    Column("metrics", JSON(none_as_null=True)),
    Column("report", JSON(none_as_null=True)),
    Column("data_info", JSON(none_as_null=True)),
    Column("model_info", JSON(none_as_null=True)),
    Column("model_sha256", String(64)),
    Column("job_id", Integer),
    Column("error_code", String(64)),
    Column("error_params", JSON(none_as_null=True)),
    Column("error_detail", Text),
    Column("created_by", String(128)),
    Column("created_at", DateTime, nullable=False),
    Column("started_at", DateTime),
    Column("finished_at", DateTime),
    Index("ix_runs_experiment", "experiment_id"),
)

QUEUED = "queued"
RUNNING = "running"
SUCCEEDED = "succeeded"
FAILED = "failed"
CANCELLED = "cancelled"
