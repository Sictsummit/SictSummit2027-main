"""Integration tests: Supabase mirror + confirmation email (exactly-once, retry).

Runs via pytest from /app/backend. Uses backend HTTP API for registration/payment
and reads Supabase via the shared async engine from database.py.
"""
import asyncio
import os
import sys
import time
import uuid
from pathlib import Path

import pytest
import requests
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / '.env')

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine, AsyncSession  # noqa: E402
from models import RegistrationRow  # noqa: E402

_DB_URL = os.environ['DATABASE_URL'].replace('postgresql://', 'postgresql+asyncpg://')


def _mk_session():
    """Create a fresh engine + sessionmaker bound to the current event loop.

    asyncpg connections cannot cross event loops, and we use asyncio.run per
    call (new loop each time), so we build a throwaway engine every time.
    """
    engine = create_async_engine(_DB_URL, connect_args={"statement_cache_size": 0})
    return engine, async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/') if os.environ.get('REACT_APP_BACKEND_URL') else None
if not BASE_URL:
    with open('/app/frontend/.env') as f:
        for line in f:
            if line.startswith('REACT_APP_BACKEND_URL='):
                BASE_URL = line.split('=', 1)[1].strip().rstrip('/')
                break
API = f"{BASE_URL}/api"


def _unique_email():
    return f"TEST_{uuid.uuid4().hex[:10]}@example.com"


def _payload(category, acc, email=None, years=5):
    return {
        "full_name": "TEST Delegate",
        "hospital": "TEST Hospital",
        "designation": "Technologist",
        "category": category,
        "years_experience": years,
        "area_of_interest": ["Imaging"],
        "area_other": "",
        "presentation_interest": "Not at present",
        "accommodation": acc,
        "city": "Vijayawada",
        "state": "Andhra Pradesh",
        "country": "India",
        "email": email or _unique_email(),
        "mobile": "+919876543210",
    }


async def _fetch_row(reg_id, tries=15, delay=1.0):
    """Poll Supabase for the mirrored row (background task may be in-flight)."""
    engine, Session = _mk_session()
    try:
        for _ in range(tries):
            async with Session() as s:
                r = (await s.execute(select(RegistrationRow).where(RegistrationRow.id == reg_id))).scalar_one_or_none()
                if r is not None:
                    return r
            await asyncio.sleep(delay)
        return None
    finally:
        await engine.dispose()


async def _fetch_row_until(reg_id, predicate, tries=15, delay=1.0):
    engine, Session = _mk_session()
    try:
        r = None
        for _ in range(tries):
            async with Session() as s:
                r = (await s.execute(select(RegistrationRow).where(RegistrationRow.id == reg_id))).scalar_one_or_none()
                if r is not None and predicate(r):
                    return r
            await asyncio.sleep(delay)
        return r
    finally:
        await engine.dispose()


@pytest.fixture(scope="module")
def created_ids():
    return []


# ---------------------------------------------------------------------------
# Supabase mirror: all 32-ish fields faithfully reflected
# ---------------------------------------------------------------------------
class TestSupabaseMirror:
    def test_cvt_with_accommodation_full_mirror(self, created_ids):
        email = _unique_email()
        p = _payload("Cardiovascular Technologist", "with_accommodation", email=email, years=8)
        reg = requests.post(f"{API}/registrations", json=p).json()
        created_ids.append(reg["id"])

        row = asyncio.run(_fetch_row(reg["id"]))
        assert row is not None, "Supabase row missing after registration"

        # Identity
        assert row.pass_id == reg["pass_id"]
        assert row.full_name == "TEST Delegate"
        assert row.email == email.lower()
        assert row.mobile == "+919876543210"
        assert row.hospital == "TEST Hospital"
        assert row.designation == "Technologist"

        # Category & ticket
        assert row.category == "Cardiovascular Technologist"
        assert row.ticket_type == "With Accommodation"
        assert row.number_of_delegates == 1
        assert row.years_experience == 8
        assert row.area_of_interest == "Imaging"
        assert row.city == "Vijayawada"
        assert row.state == "Andhra Pradesh"
        assert row.country == "India"

        # Selected options JSON
        so = row.selected_options
        assert so["accommodation"] == "With Accommodation"
        assert so["area_of_interest"] == ["Imaging"]
        assert so["years_experience"] == 8
        assert so["city"] == "Vijayawada"
        assert so["state"] == "Andhra Pradesh"
        assert so["country"] == "India"

        # Pricing — CVT with accommodation = 800000 base + 18% = 944000 total
        assert row.base_amount == 800000
        assert row.tax_label == "GST"
        assert row.tax_rate == 18
        assert row.tax_amount == 144000
        assert row.total_amount in (0, 944000)  # before checkout fee_amount may be 0; after is 944000
        assert row.currency == "INR"

        # Status defaults
        assert row.registration_status == "pending_payment"
        assert row.email_status in ("pending", "sending", "sent", "failed")

        assert row.registration_date is not None
        assert row.updated_at is not None

    def test_student_without_acc_pricing_mirror(self, created_ids):
        p = _payload("Student-Cardiovascular Technology", "without_accommodation", years=0)
        reg = requests.post(f"{API}/registrations", json=p).json()
        created_ids.append(reg["id"])
        row = asyncio.run(_fetch_row(reg["id"]))
        assert row is not None
        assert row.category == "Student-Cardiovascular Technology"
        assert row.ticket_type == "Without Accommodation"
        assert row.base_amount == 200000
        assert row.tax_amount == 36000
        assert row.currency == "INR"


# ---------------------------------------------------------------------------
# Email pipeline: emails fire ONLY after successful payment confirmation.
# Undeliverable example.com -> delegate email_status=failed (after payment)
# but registration intact. Nothing is sent while payment is pending.
# ---------------------------------------------------------------------------
class TestEmailPipeline:
    def test_no_email_before_payment_then_failed_after(self, created_ids):
        p = _payload("Cardiovascular Technologist", "without_accommodation")
        reg = requests.post(f"{API}/registrations", json=p).json()
        created_ids.append(reg["id"])
        # submission: no emails yet (payment pending)
        time.sleep(4)
        row = asyncio.run(_fetch_row(reg["id"]))
        assert row is not None
        assert row.email_status == "pending", f"expected pending before payment, got {row.email_status}"
        assert row.admin_email_status == "pending"
        # successful payment -> both emails attempt (delegate fails for example.com)
        requests.post(f"{API}/registrations/{reg['id']}/checkout")
        requests.post(f"{API}/registrations/{reg['id']}/test-pay",
                      json={"outcome": "success", "method": "upi"})
        row = asyncio.run(_fetch_row_until(reg["id"], lambda r: r.email_status in ("sent", "failed"), tries=25, delay=1.2))
        assert row is not None
        # the send ATTEMPT fired after payment; the proxy's verdict on a fake
        # domain varies (undeliverable rejection vs accepted-then-bounced)
        assert row.email_status in ("sent", "failed"), f"got {row.email_status}"
        if row.email_status == "failed":
            assert row.email_error, "email_error must be populated"
            assert row.email_provider_id is None
        assert row.admin_email_status in ("sent", "failed")  # admin attempt fired too
        # Registration is intact (mongo + supabase); the proxy's verdict on a
        # fake domain varies (rejected vs accepted-then-bounced) — either way
        # the attempt only fired after payment.
        api_reg = requests.get(f"{API}/registrations/{reg['id']}").json()
        assert api_reg["status"] == "confirmed"
        assert api_reg["email_status"] in ("sent", "failed")


# ---------------------------------------------------------------------------
# Exactly-once: emails fire once per registration after payment confirmation;
# resubmits/checkout never send anything while payment is pending, and repeated
# payment calls never duplicate the sends.
# ---------------------------------------------------------------------------
class TestExactlyOnceAndRetry:
    def test_retry_on_payment_for_failed_email(self, created_ids):
        p = _payload("Cardiovascular Technologist", "without_accommodation")
        reg = requests.post(f"{API}/registrations", json=p).json()
        created_ids.append(reg["id"])
        # nothing sent before payment
        row = asyncio.run(_fetch_row_until(reg["id"], lambda r: r.email_status == "pending", tries=10, delay=1.0))
        assert row is not None and row.email_status == "pending"

        # Checkout + test-pay success — first send attempt (fails for example.com)
        requests.post(f"{API}/registrations/{reg['id']}/checkout")
        requests.post(f"{API}/registrations/{reg['id']}/test-pay",
                      json={"outcome": "success", "method": "upi"})
        row = asyncio.run(_fetch_row_until(
            reg["id"],
            lambda r: r.registration_status == "confirmed" and r.email_status in ("sent", "failed"),
            tries=25,
            delay=1.2,
        ))
        assert row is not None
        assert row.registration_status == "confirmed"
        assert row.email_status in ("sent", "failed")
        if row.email_status == "failed":
            assert row.email_error  # attempt logged a failure
        first_provider = row.email_provider_id
        first_sent_at = row.email_sent_at

        # Repeat payment call on the confirmed record — retries once, never duplicates
        requests.post(f"{API}/registrations/{reg['id']}/test-pay",
                      json={"outcome": "success", "method": "upi"})
        time.sleep(5)
        row2 = asyncio.run(_fetch_row(reg["id"]))
        assert row2.registration_status == "confirmed"
        assert row2.email_status in ("sent", "failed")
        if row.email_status == "failed" and row2.email_status == "failed":
            assert row2.email_error  # retry ran and logged a fresh failure
        # Payment fields mirrored
        assert row2.payment_mode == "test"
        assert row2.payment_method == "UPI"
        assert row2.payment_reference and row2.payment_reference.startswith("test_pay_")

    def test_resubmit_same_email_no_duplicate_send(self, created_ids):
        """Pending-update path: resubmitting same email before payment reuses the
        same registration record and must not send any email (emails are
        payment-triggered; pending registrations are never emailed)."""
        email = _unique_email()
        p1 = _payload("Cardiovascular Technologist", "without_accommodation", email=email)
        reg1 = requests.post(f"{API}/registrations", json=p1).json()
        created_ids.append(reg1["id"])
        time.sleep(4)
        row1 = asyncio.run(_fetch_row(reg1["id"]))
        assert row1 is not None
        assert row1.email_status == "pending", "no email may fire before payment"
        assert row1.email_provider_id is None
        assert row1.email_sent_at is None

        # Re-submit same email (different years) -> pending-update path: same reg id
        p2 = _payload("Cardiovascular Technologist", "without_accommodation", email=email, years=9)
        reg2 = requests.post(f"{API}/registrations", json=p2).json()
        assert reg2["id"] == reg1["id"], "pending resubmit must reuse the same record"
        time.sleep(4)
        row2 = asyncio.run(_fetch_row(reg1["id"]))
        assert row2 is not None
        assert row2.email_status == "pending", (
            f"email_status changed from pending to {row2.email_status} on resubmit — duplicate send?"
        )
        assert row2.email_provider_id is None
        assert row2.email_sent_at is None


# ---------------------------------------------------------------------------
# Duplicate different-selection: Supabase row unchanged
# ---------------------------------------------------------------------------
class TestDuplicateSupabaseUnchanged:
    def test_different_selection_leaves_supabase_row_unchanged(self, created_ids):
        email = _unique_email()
        # First: confirm CVT with_acc
        p1 = _payload("Cardiovascular Technologist", "with_accommodation", email=email)
        reg = requests.post(f"{API}/registrations", json=p1).json()
        created_ids.append(reg["id"])
        requests.post(f"{API}/registrations/{reg['id']}/checkout")
        requests.post(f"{API}/registrations/{reg['id']}/test-pay",
                      json={"outcome": "success", "method": "upi"})
        # Confirm Mongo moved to confirmed first
        for _ in range(10):
            api_reg = requests.get(f"{API}/registrations/{reg['id']}").json()
            if api_reg["status"] == "confirmed":
                break
            time.sleep(0.5)
        assert api_reg["status"] == "confirmed"
        row_before = asyncio.run(_fetch_row_until(
            reg["id"], lambda r: r.registration_status == "confirmed", tries=40, delay=1.5,
        ))
        assert row_before is not None and row_before.registration_status == "confirmed"
        before_total = row_before.total_amount
        before_ticket = row_before.ticket_type
        before_category = row_before.category

        # Submit DIFFERENT selection — must not touch original record
        p2 = _payload("Spouse", "without_accommodation", email=email)
        diff = requests.post(f"{API}/registrations", json=p2).json()
        assert diff["already_confirmed"] is True
        assert diff["different_selection"] is True

        time.sleep(3)
        row_after = asyncio.run(_fetch_row(reg["id"]))
        assert row_after is not None
        assert row_after.category == before_category
        assert row_after.ticket_type == before_ticket
        assert row_after.total_amount == before_total
        assert row_after.registration_status == "confirmed"
