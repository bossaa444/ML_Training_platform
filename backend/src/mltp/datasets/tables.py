from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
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

# Mirrors migrations/versions/0002_create_datasets.py, 0003, 0004, 0008_roles_projects.py
# and 0009_image_datasets.py. The migrations are the source of truth.
datasets = Table(
    "datasets",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(255), nullable=False),
    Column("created_by", String(128)),
    Column("created_at", DateTime, nullable=False),
    Column(
        "project_id",
        Integer,
        ForeignKey("projects.id", ondelete="RESTRICT", name="fk_datasets_project"),
        nullable=False,
    ),
    Column("kind", String(16), nullable=False, server_default="table"),
    CheckConstraint("kind IN ('table', 'image')", name="ck_datasets_kind"),
    Index("ix_datasets_project", "project_id"),
)

dataset_versions = Table(
    "dataset_versions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("dataset_id", Integer, ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False),
    Column("version", Integer, nullable=False),
    Column("status", String(16), nullable=False),
    Column("original_filename", String(255), nullable=False),
    Column("source_bytes", BigInteger, nullable=False),
    Column("encoding_choice", String(16), nullable=False, server_default="auto"),
    Column("encoding", String(16)),
    Column("raw_path", Text),
    Column("parquet_path", Text),
    Column("rows", BigInteger),
    Column("columns", JSON(none_as_null=True)),
    Column("size_bytes", BigInteger),
    Column("types_inferred", Boolean),
    Column("warnings", JSON, nullable=False),
    Column("job_id", Integer),
    Column("profile", JSON(none_as_null=True)),
    Column("profile_job_id", Integer),
    Column("source_version", Integer),
    Column("recipe", JSON(none_as_null=True)),
    Column("error_code", String(64)),
    Column("error_detail", Text),
    Column("created_at", DateTime, nullable=False),
    Column("ready_at", DateTime),
    UniqueConstraint("dataset_id", "version", name="uq_dataset_version"),
    Index("ix_dataset_versions_dataset", "dataset_id"),
)

PROCESSING = "processing"
READY = "ready"
FAILED = "failed"
CANCELLED = "cancelled"
