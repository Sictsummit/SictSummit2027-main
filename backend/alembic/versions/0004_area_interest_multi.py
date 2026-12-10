"""Widen area_of_interest to text for multi-select (checkbox) interests.

Revision ID: 0004_area_interest_multi
Revises: 0003_area_other_presentation
Create Date: 2026-12
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_area_interest_multi"
down_revision = "0003_area_other_presentation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Multi-select interests are stored comma-joined; varchar(80) is too short.
    # Existing single-value rows remain valid text — earlier selections preserved.
    op.alter_column("registrations", "area_of_interest",
                    existing_type=sa.String(length=80), type_=sa.Text())


def downgrade() -> None:
    op.alter_column("registrations", "area_of_interest",
                    existing_type=sa.Text(), type_=sa.String(length=80))
