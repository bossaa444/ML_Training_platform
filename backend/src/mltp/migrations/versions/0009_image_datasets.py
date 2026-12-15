"""add datasets.kind (table | image) and widen runs.task

Revision ID: 0009
Revises: 0008

``datasets.kind`` tells a CSV/table dataset from an image dataset; every existing row is a
table. ``runs.task`` was VARCHAR(16), too short for ``image_classification`` (20 characters),
so it is widened to 32. There is no CHECK on ``runs.task``. Both changes rebuild the table on
SQLite; ``env.py`` switches ``foreign_keys`` off for the whole run, as for 0008.
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("datasets") as batch:
        batch.add_column(
            sa.Column("kind", sa.String(16), nullable=False, server_default="table"),
        )
        batch.create_check_constraint("ck_datasets_kind", "kind IN ('table', 'image')")

    with op.batch_alter_table("runs") as batch:
        batch.alter_column(
            "task",
            existing_type=sa.String(16),
            type_=sa.String(32),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.alter_column(
            "task",
            existing_type=sa.String(32),
            type_=sa.String(16),
            existing_nullable=False,
        )

    with op.batch_alter_table("datasets") as batch:
        batch.drop_constraint("ck_datasets_kind", type_="check")
        batch.drop_column("kind")
