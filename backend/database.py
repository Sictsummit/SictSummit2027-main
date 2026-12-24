import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from models import RegistrationRow, PresentationRow

load_dotenv(Path(__file__).parent / '.env')

logger = logging.getLogger(__name__)

DATABASE_URL = os.environ.get('DATABASE_URL')

engine = None
AsyncSessionLocal = None
if DATABASE_URL:
    engine = create_async_engine(
        DATABASE_URL.replace('postgresql://', 'postgresql+asyncpg://'),
        pool_size=5,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=1800,
        pool_pre_ping=False,
        echo=False,
        connect_args={"statement_cache_size": 0},  # required for the Supabase transaction pooler
    )
    AsyncSessionLocal = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
else:
    logger.warning("DATABASE_URL not configured - Supabase registration sync is disabled")

ACC_LABELS = {"with_accommodation": "With Accommodation", "without_accommodation": "Without Accommodation"}


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None


def _interests_list(reg) -> list:
    raw = reg.area_of_interest
    if isinstance(raw, (list, tuple)):
        return [str(i).strip() for i in raw if str(i).strip()]
    return [raw.strip()] if isinstance(raw, str) and raw.strip() else []


async def upsert_registration(reg, pricing: dict) -> bool:
    """Mirror a registration (and its latest payment/email state) into Supabase.

    Never raises: a Supabase outage must not lose or break a registration.
    Uses a true PostgreSQL INSERT ... ON CONFLICT DO UPDATE (session.merge() is
    unreliable across the transaction pooler and fails with duplicate-key errors
    on every update path).
    """
    if AsyncSessionLocal is None:
        return False
    try:
        ticket_type = ACC_LABELS.get(reg.accommodation or "", "Standard")
        fields = {
            "id": reg.id,
            # Event Registration ID is issued only on confirmed payment; pending
            # rows carry a unique, self-explanatory placeholder (VARCHAR(32))
            "pass_id": reg.pass_id or ("PENDING-" + (reg.id or "").replace("-", "")[:23]),
            "full_name": reg.full_name,
            "email": reg.email,
            "mobile": reg.mobile,
            "hospital": reg.hospital,
            "designation": reg.designation,
            "category": reg.category,
            "ticket_type": ticket_type,
            "years_experience": reg.years_experience or 0,
            "area_of_interest": ", ".join(_interests_list(reg)),
            "area_other": reg.area_other or "",
            "presentation_interest": reg.presentation_interest or "",
            "city": reg.city,
            "state": reg.state,
            "country": reg.country,
            "number_of_delegates": 1,
            "selected_options": {
                "accommodation": ticket_type,
                "area_of_interest": _interests_list(reg),
                "area_other": reg.area_other or "",
                "years_experience": reg.years_experience or 0,
                "city": reg.city,
                "state": reg.state,
                "country": reg.country,
                "presentation_interest": reg.presentation_interest or "",
            },
            "base_amount": int(pricing.get("base", 0)),
            "tax_label": str(pricing.get("tax_label", "")),
            "tax_rate": int(pricing.get("tax_rate", 18)),
            "tax_amount": int(pricing.get("tax_amount", 0)),
            "total_amount": int(reg.fee_amount or pricing.get("total", 0)),
            "currency": reg.currency or "INR",
            "registration_status": reg.status,
            "payment_mode": reg.payment_mode,
            "payment_method": reg.payment_method,
            "payment_reference": reg.payment_id,
            "email_status": reg.email_status,
            "email_error": reg.email_error,
            "email_provider_id": reg.email_provider_id,
            "email_sent_at": _parse_dt(reg.email_sent_at),
            "admin_email_status": reg.admin_email_status,
            "admin_email_error": reg.admin_email_error,
            "admin_email_provider_id": reg.admin_email_provider_id,
            "admin_email_sent_at": _parse_dt(reg.admin_email_sent_at),
            "registration_date": _parse_dt(reg.created_at) or datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
        async with AsyncSessionLocal() as session:
            stmt = pg_insert(RegistrationRow).values(**fields)
            stmt = stmt.on_conflict_do_update(
                index_elements=[RegistrationRow.__table__.c.id],
                set_={key: stmt.excluded[key] for key in fields if key != "id"},
            )
            await session.execute(stmt)
            await session.commit()
        return True
    except Exception as exc:
        logger.error("Supabase sync failed for %s: %s", getattr(reg, 'pass_id', None) or getattr(reg, 'id', '?'), exc)
        return False


async def upsert_presentation(sub) -> bool:
    """Mirror a presentation submission into the Supabase presentation_submissions
    table. Never raises: a Supabase outage must not lose or break a submission.
    Upserts by the submission ID so mirror retries can never duplicate rows; the
    caller records mirror_status='pending'/'failed' when this returns False and
    retries later without asking the delegate to resubmit."""
    if AsyncSessionLocal is None:
        return False
    try:
        f = sub.get("file") or {}
        fields = {
            "id": sub["id"],
            "email": sub["email"],
            "salutation": sub.get("salutation") or "",
            "full_name": sub["full_name"],
            "designation": sub["designation"],
            "hospital": sub["hospital"],
            "place": sub["place"],
            "state": sub["state"],
            "mobile": sub["mobile"],
            "whatsapp": sub["whatsapp"],
            "registered": sub["registered"],
            "registration_number": sub.get("registration_number") or "",
            "international": sub.get("international") or "no",
            "presentation_title": sub["presentation_title"],
            "remarks": sub.get("remarks") or "",
            "file_name": (f.get("file_name") or "")[:200],
            "file_content_type": (f.get("content_type") or "")[:100],
            "file_size": int(f.get("size") or 0),
            "file_gridfs_id": str(f.get("gridfs_id") or ""),
            "storage_path": sub.get("storage_path") or "",
            "submission_status": sub.get("status") or "submitted",
            "email_status": sub.get("email_status") or "pending",
            "email_error": sub.get("email_error"),
            "email_provider_id": sub.get("email_provider_id"),
            "email_sent_at": _parse_dt(sub.get("email_sent_at")),
            "admin_email_status": sub.get("admin_email_status") or "pending",
            "admin_email_error": sub.get("admin_email_error"),
            "admin_email_provider_id": sub.get("admin_email_provider_id"),
            "admin_email_sent_at": _parse_dt(sub.get("admin_email_sent_at")),
            "created_at": _parse_dt(sub.get("created_at")) or datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
        async with AsyncSessionLocal() as session:
            stmt = pg_insert(PresentationRow).values(**fields)
            stmt = stmt.on_conflict_do_update(
                index_elements=[PresentationRow.__table__.c.id],
                set_={key: stmt.excluded[key] for key in fields if key != "id"},
            )
            await session.execute(stmt)
            await session.commit()
        return True
    except Exception as exc:
        logger.error("Supabase presentation sync failed for %s: %s", sub.get("id", "?"), exc)
        return False
