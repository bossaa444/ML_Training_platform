from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
)

metadata = MetaData()

# Mirrors migrations/versions/0006_create_connectors.py and 0008_roles_projects.py. The
# migrations are the source of truth.
# ``secret`` holds an encrypted token, never the passwords and tokens themselves.
connectors = Table(
    "connectors",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(255), nullable=False),
    Column("kind", String(16), nullable=False),
    Column("config", JSON, nullable=False),
    Column("secret", Text),
    Column("dataset_id", Integer, ForeignKey("datasets.id", ondelete="SET NULL")),
    Column("created_by", String(128)),
    Column("created_at", DateTime, nullable=False),
    Column("last_fetched_at", DateTime),
    Column(
        "project_id",
        Integer,
        ForeignKey("projects.id", ondelete="RESTRICT", name="fk_connectors_project"),
        nullable=False,
    ),
    Index("ix_connectors_project", "project_id"),
)
