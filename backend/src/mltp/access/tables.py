from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
)

metadata = MetaData()

# Mirrors migrations/versions/0008_roles_projects.py. The migration is the source of truth.
projects = Table(
    "projects",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(80), nullable=False),
    Column("name_key", String(80), nullable=False, unique=True),
    Column("created_by", String(128)),
    Column("created_at", DateTime, nullable=False),
)

project_members = Table(
    "project_members",
    metadata,
    Column("project_id", Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("role", String(16), nullable=False),
    Column("added_at", DateTime, nullable=False),
    PrimaryKeyConstraint("project_id", "user_id"),
    CheckConstraint("role IN ('owner', 'editor', 'viewer')", name="ck_project_members_role"),
    Index("ix_project_members_user", "user_id"),
)

OWNER = "owner"
EDITOR = "editor"
VIEWER = "viewer"

PROJECT_ROLES = (OWNER, EDITOR, VIEWER)
