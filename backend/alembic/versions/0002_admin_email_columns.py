"""Admin + delegate email status columns.

Revision ID: 0002_admin_email_columns
Revises: 0001_registrations
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_admin_email_columns"
down_revision = "0001_registrations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("registrations", sa.Column("admin_email_status", sa.String(length=16), nullable=False, server_default="pending"))
    op.add_column("registrations", sa.Column("admin_email_error", sa.Text(), nullable=True))
    op.add_column("registrations", sa.Column("admin_email_provider_id", sa.String(length=64), nullable=True))
    op.add_column("registrations", sa.Column("admin_email_sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("registrations", "admin_email_sent_at")
    op.drop_column("registrations", "admin_email_provider_id")
    op.drop_column("registrations", "admin_email_error")
    op.drop_column("registrations", "admin_email_status")
