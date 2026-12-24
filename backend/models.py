from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RegistrationRow(Base):
    """Mirror of one delegate registration (SICT National Summit 2027)."""

    __tablename__ = "registrations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    pass_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), index=True)
    mobile: Mapped[str] = mapped_column(String(24))
    hospital: Mapped[str] = mapped_column(String(160))
    designation: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(80), index=True)
    ticket_type: Mapped[str] = mapped_column(String(80))
    years_experience: Mapped[int] = mapped_column(Integer, default=0)
    area_of_interest: Mapped[str] = mapped_column(Text, default="")  # comma-joined multi-select (migration 0004 widened varchar(80) → text)
    area_other: Mapped[str] = mapped_column(String(255), default="")
    presentation_interest: Mapped[str] = mapped_column(String(20), default="")
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(100))
    number_of_delegates: Mapped[int] = mapped_column(Integer, default=1)
    selected_options: Mapped[dict] = mapped_column(JSON, default=dict)
    base_amount: Mapped[int] = mapped_column(BigInteger, default=0)
    tax_label: Mapped[str] = mapped_column(String(20), default="")
    tax_rate: Mapped[int] = mapped_column(Integer, default=18)
    tax_amount: Mapped[int] = mapped_column(BigInteger, default=0)
    total_amount: Mapped[int] = mapped_column(BigInteger, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    registration_status: Mapped[str] = mapped_column(String(32), default="pending_payment", index=True)
    payment_mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    payment_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email_status: Mapped[str] = mapped_column(String(16), default="pending")
    email_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_provider_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_email_status: Mapped[str] = mapped_column(String(16), default="pending")
    admin_email_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_email_provider_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    admin_email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    registration_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PresentationRow(Base):
    """Mirror of one scientific presentation submission (SICT National Summit 2027)."""

    __tablename__ = "presentation_submissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    salutation: Mapped[str] = mapped_column(String(10), default="")
    full_name: Mapped[str] = mapped_column(String(120))
    designation: Mapped[str] = mapped_column(String(120))
    hospital: Mapped[str] = mapped_column(String(160))
    place: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(100))
    mobile: Mapped[str] = mapped_column(String(24))
    whatsapp: Mapped[str] = mapped_column(String(24))
    registered: Mapped[str] = mapped_column(String(8))  # 'yes' | 'not_yet'
    registration_number: Mapped[str] = mapped_column(String(40), default="")
    international: Mapped[str] = mapped_column(String(8), default="no")  # 'yes' | 'no'
    presentation_title: Mapped[str] = mapped_column(String(300))
    remarks: Mapped[str] = mapped_column(Text, default="")
    file_name: Mapped[str] = mapped_column(String(200), default="")
    file_content_type: Mapped[str] = mapped_column(String(100), default="")
    file_size: Mapped[int] = mapped_column(BigInteger, default=0)
    file_gridfs_id: Mapped[str] = mapped_column(String(64), default="")
    storage_path: Mapped[str] = mapped_column(String(300), default="")
    submission_status: Mapped[str] = mapped_column(String(32), default="submitted")
    mirror_status: Mapped[str] = mapped_column(String(16), default="pending")
    email_status: Mapped[str] = mapped_column(String(16), default="pending")
    email_error: Mapped[str] = mapped_column(Text, default="")
    email_provider_id: Mapped[str] = mapped_column(String(64), default="")
    email_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_email_status: Mapped[str] = mapped_column(String(16), default="pending")
    admin_email_error: Mapped[str] = mapped_column(Text, default="")
    admin_email_provider_id: Mapped[str] = mapped_column(String(64), default="")
    admin_email_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

# presentation_submissions gained these columns with the two-email + international
# update (added directly on Supabase; see server.py / database.py)
