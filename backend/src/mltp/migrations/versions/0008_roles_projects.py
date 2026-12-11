"""add user roles, projects and project membership

Revision ID: 0008
Revises: 0007

SQLite cannot add a NOT NULL foreign key column in place, so the datasets, connectors,
jobs and users tables are rebuilt with ``op.batch_alter_table``. A rebuild drops the old
table, which would fire ON DELETE actions on child rows (experiments, sessions, ...) while
foreign keys are enforced. ``env.py`` therefore switches ``foreign_keys`` off for the whole
run (the pragma is a no-op inside a transaction, so it cannot be done here).
"""

from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

DEFAULT_PROJECT_NAME = "Default"
DEFAULT_PROJECT_KEY = "default"


def upgrade() -> None:
    bind = op.get_bind()

    # 1. users: role + disabled_at. Every existing account becomes an admin.
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("role", sa.String(16), nullable=False, server_default="member"))
        batch.add_column(sa.Column("disabled_at", sa.DateTime, nullable=True))
        batch.create_check_constraint("ck_users_role", "role IN ('admin', 'member')")
    bind.execute(sa.text("UPDATE users SET role = 'admin'"))

    # 2. projects + project_members
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("name_key", sa.String(80), nullable=False, unique=True),
        sa.Column("created_by", sa.String(128)),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "project_members",
        sa.Column(
            "project_id",
            sa.Integer,
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("added_at", sa.DateTime, nullable=False),
        sa.PrimaryKeyConstraint("project_id", "user_id"),
        sa.CheckConstraint("role IN ('owner', 'editor', 'viewer')", name="ck_project_members_role"),
    )
    op.create_index("ix_project_members_user", "project_members", ["user_id"])

    # 3. Default project when there is existing data.
    has_data = any(
        bind.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar_one() > 0  # noqa: S608 - fixed names
        for table in ("users", "datasets", "connectors", "jobs")
    )
    default_id: int | None = None
    if has_data:
        now = datetime.now(UTC).replace(tzinfo=None)
        result = bind.execute(
            sa.text(
                "INSERT INTO projects (name, name_key, created_by, created_at) "
                "VALUES (:name, :key, NULL, :now)"
            ),
            {"name": DEFAULT_PROJECT_NAME, "key": DEFAULT_PROJECT_KEY, "now": now},
        )
        default_id = int(result.lastrowid)
        bind.execute(
            sa.text(
                "INSERT INTO project_members (project_id, user_id, role, added_at) "
                "SELECT :pid, id, 'owner', :now FROM users"
            ),
            {"pid": default_id, "now": now},
        )

    # 4. project_id columns: nullable first, backfill, then tighten.
    for table in ("datasets", "connectors", "jobs"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("project_id", sa.Integer, nullable=True))
        if default_id is not None:
            bind.execute(sa.text(f"UPDATE {table} SET project_id = :pid"), {"pid": default_id})  # noqa: S608 - fixed names

    for table in ("datasets", "connectors"):
        with op.batch_alter_table(table) as batch:
            batch.alter_column("project_id", existing_type=sa.Integer, nullable=False)
            batch.create_foreign_key(
                f"fk_{table}_project",
                "projects",
                ["project_id"],
                ["id"],
                ondelete="RESTRICT",
            )
            batch.create_index(f"ix_{table}_project", ["project_id"])

    with op.batch_alter_table("jobs") as batch:
        batch.create_foreign_key(
            "fk_jobs_project", "projects", ["project_id"], ["id"], ondelete="CASCADE"
        )
        batch.create_index("ix_jobs_project", ["project_id"])


def downgrade() -> None:
    for table in ("jobs", "connectors", "datasets"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_project")
            batch.drop_constraint(f"fk_{table}_project", type_="foreignkey")
            batch.drop_column("project_id")

    op.drop_index("ix_project_members_user", table_name="project_members")
    op.drop_table("project_members")
    op.drop_table("projects")

    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("ck_users_role", type_="check")
        batch.drop_column("disabled_at")
        batch.drop_column("role")
