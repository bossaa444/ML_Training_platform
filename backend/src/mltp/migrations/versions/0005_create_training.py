"""create experiments and runs

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "experiments",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column(
            "dataset_id",
            sa.Integer,
            sa.ForeignKey("datasets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target", sa.String(512), nullable=False),
        sa.Column("created_by", sa.String(128)),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("dataset_id", "target", name="uq_experiment_dataset_target"),
    )
    op.create_table(
        "runs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "experiment_id",
            sa.Integer,
            sa.ForeignKey("experiments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("dataset_version", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("model_id", sa.String(64), nullable=False),
        sa.Column("task", sa.String(16), nullable=False),
        sa.Column("task_guessed", sa.Boolean, nullable=False),
        sa.Column("target", sa.String(512), nullable=False),
        sa.Column("features", sa.JSON, nullable=False),
        sa.Column("params", sa.JSON, nullable=False),
        sa.Column("test_size", sa.Float, nullable=False),
        sa.Column("seed", sa.Integer, nullable=False),
        sa.Column("use_gpu", sa.Boolean, nullable=False),
        sa.Column("metrics", sa.JSON(none_as_null=True)),
        sa.Column("report", sa.JSON(none_as_null=True)),
        sa.Column("data_info", sa.JSON(none_as_null=True)),
        sa.Column("model_info", sa.JSON(none_as_null=True)),
        sa.Column("model_sha256", sa.String(64)),
        sa.Column("job_id", sa.Integer),
        sa.Column("error_code", sa.String(64)),
        sa.Column("error_params", sa.JSON(none_as_null=True)),
        sa.Column("error_detail", sa.Text),
        sa.Column("created_by", sa.String(128)),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("started_at", sa.DateTime),
        sa.Column("finished_at", sa.DateTime),
    )
    op.create_index("ix_runs_experiment", "runs", ["experiment_id"])


def downgrade() -> None:
    op.drop_index("ix_runs_experiment", table_name="runs")
    op.drop_table("runs")
    op.drop_table("experiments")
