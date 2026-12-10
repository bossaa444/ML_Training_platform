from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, MetaData, String, Table, Text

metadata = MetaData()

# Mirrors migrations/versions/0006_create_connectors.py. The migration is the source of truth.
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
)
