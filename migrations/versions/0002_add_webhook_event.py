"""Add verified Git webhook receipt storage.

Revision ID: 0002_add_webhook_event
Revises: 0001_initial_schema
Create Date: 2026-12-24
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_add_webhook_event"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "webhook_event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("delivery_id", sa.String(length=120), nullable=False),
        sa.Column("event_name", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_webhook_event_delivery_id",
        "webhook_event",
        ["delivery_id"],
        unique=True,
    )


def downgrade():
    op.drop_index("ix_webhook_event_delivery_id", table_name="webhook_event")
    op.drop_table("webhook_event")
