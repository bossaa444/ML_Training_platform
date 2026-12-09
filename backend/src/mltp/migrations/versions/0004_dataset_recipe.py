"""record which version and recipe a dataset version was made from

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dataset_versions", sa.Column("source_version", sa.Integer))
    op.add_column("dataset_versions", sa.Column("recipe", sa.JSON(none_as_null=True)))


def downgrade() -> None:
    op.drop_column("dataset_versions", "recipe")
    op.drop_column("dataset_versions", "source_version")
