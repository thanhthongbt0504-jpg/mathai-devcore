"""Add durable development orchestration runs and append-only events.

Revision ID: 0003_development_runs
Revises: 0002_add_webhook_event
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_development_runs"
down_revision = "0002_add_webhook_event"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "development_run",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("task_id", sa.Integer(), sa.ForeignKey("task.id"), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("idempotency_key_hash", sa.String(length=64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("safe_error_code", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("idempotency_key_hash", name="uq_development_run_idempotency_hash"),
    )
    op.create_index("ix_development_run_task_id", "development_run", ["task_id"])
    op.create_index("ix_development_run_state", "development_run", ["state"])
    op.create_index("ix_development_run_created_at", "development_run", ["created_at"])

    op.create_table(
        "run_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.String(length=36), sa.ForeignKey("development_run.id"), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("from_state", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("to_state", sa.String(length=32), nullable=False),
        sa.Column("actor_type", sa.String(length=16), nullable=False),
        sa.Column("redacted_summary", sa.String(length=180), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_run_event_run_id", "run_event", ["run_id"])
    op.create_index("ix_run_event_created_at", "run_event", ["created_at"])


def downgrade():
    op.drop_index("ix_run_event_created_at", table_name="run_event")
    op.drop_index("ix_run_event_run_id", table_name="run_event")
    op.drop_table("run_event")
    op.drop_index("ix_development_run_created_at", table_name="development_run")
    op.drop_index("ix_development_run_state", table_name="development_run")
    op.drop_index("ix_development_run_task_id", table_name="development_run")
    op.drop_table("development_run")
