"""Area specialization (Others) + presentation interest columns.

Revision ID: 0003_area_other_presentation
Revises: 0002_admin_email_columns
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_area_other_presentation"
down_revision = "0002_admin_email_columns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("registrations", sa.Column("area_other", sa.String(length=255), nullable=False, server_default=""))
    op.add_column("registrations", sa.Column("presentation_interest", sa.String(length=20), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("registrations", "presentation_interest")
    op.drop_column("registrations", "area_other")
