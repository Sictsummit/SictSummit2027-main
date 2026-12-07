"""Registrations table (Supabase mirror of delegate registrations).

Revision ID: 0001_registrations
Revises:
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa

revision = "0001_registrations"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "registrations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("pass_id", sa.String(length=32), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("mobile", sa.String(length=24), nullable=False),
        sa.Column("hospital", sa.String(length=160), nullable=False),
        sa.Column("designation", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("ticket_type", sa.String(length=80), nullable=False),
        sa.Column("years_experience", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("area_of_interest", sa.String(length=80), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("country", sa.String(length=100), nullable=False),
        sa.Column("number_of_delegates", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("selected_options", sa.JSON(), nullable=True),
        sa.Column("base_amount", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("tax_label", sa.String(length=20), nullable=False, server_default=""),
        sa.Column("tax_rate", sa.Integer(), nullable=False, server_default="18"),
        sa.Column("tax_amount", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("total_amount", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default="INR"),
        sa.Column("registration_status", sa.String(length=32), nullable=False, server_default="pending_payment"),
        sa.Column("payment_mode", sa.String(length=16), nullable=True),
        sa.Column("payment_method", sa.String(length=40), nullable=True),
        sa.Column("payment_reference", sa.String(length=64), nullable=True),
        sa.Column("email_status", sa.String(length=16), nullable=False, server_default="pending"),
        sa.Column("email_error", sa.Text(), nullable=True),
        sa.Column("email_provider_id", sa.String(length=64), nullable=True),
        sa.Column("email_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("registration_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_registrations_pass_id", "registrations", ["pass_id"], unique=True)
    op.create_index("ix_registrations_email", "registrations", ["email"])
    op.create_index("ix_registrations_category", "registrations", ["category"])
    op.create_index("ix_registrations_registration_status", "registrations", ["registration_status"])
    # Lock down the public Supabase API (anon/authenticated roles): RLS with no policies
    # means the data is only reachable through the secure backend connection.
    op.execute("ALTER TABLE registrations ENABLE ROW LEVEL SECURITY;")


def downgrade() -> None:
    op.drop_table("registrations")
