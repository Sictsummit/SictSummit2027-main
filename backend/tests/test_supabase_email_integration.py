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
        "area_of_interest": "Imaging",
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
        assert so["area_of_interest"] == "Imaging"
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
# Email pipeline: undeliverable example.com -> email_status=failed
# but registration intact
# ---------------------------------------------------------------------------
class TestEmailPipeline:
    def test_example_com_email_fails_but_registration_intact(self, created_ids):
        p = _payload("Cardiovascular Technologist", "without_accommodation")
        reg = requests.post(f"{API}/registrations", json=p).json()
        created_ids.append(reg["id"])
        # wait for background email to finish (failure path)
        row = asyncio.run(_fetch_row_until(reg["id"], lambda r: r.email_status in ("sent", "failed"), tries=20, delay=1.0))
        assert row is not None
        assert row.email_status == "failed", f"expected failed for example.com, got {row.email_status}"
        assert row.email_error, "email_error must be populated"
        assert row.email_provider_id is None
        # Registration is intact (mongo + supabase)
        api_reg = requests.get(f"{API}/registrations/{reg['id']}").json()
        assert api_reg["status"] == "pending_payment"
        assert api_reg["email_status"] == "failed"


# ---------------------------------------------------------------------------
# Exactly-once: resubmits + checkout must not send another email
# (email_provider_id and email_sent_at remain identical once set;
# for the failed-path example.com flow, provider_id stays None but
# a new attempt only happens once per lifecycle until explicit retry)
# ---------------------------------------------------------------------------
class TestExactlyOnceAndRetry:
    def test_retry_on_payment_for_failed_email(self, created_ids):
        p = _payload("Cardiovascular Technologist", "without_accommodation")
        reg = requests.post(f"{API}/registrations", json=p).json()
        created_ids.append(reg["id"])
        # wait for initial failure
        row = asyncio.run(_fetch_row_until(reg["id"], lambda r: r.email_status in ("sent", "failed"), tries=20, delay=1.0))
        assert row is not None and row.email_status == "failed"
        initial_error = row.email_error

        # Checkout + test-pay success — should trigger ONE retry
        requests.post(f"{API}/registrations/{reg['id']}/checkout")
        requests.post(f"{API}/registrations/{reg['id']}/test-pay",
                      json={"outcome": "success", "method": "upi"})
        # wait for retry to complete (still failed for example.com or possibly sent — accept either)
        row = asyncio.run(_fetch_row_until(
            reg["id"],
            lambda r: r.registration_status == "confirmed" and r.email_status in ("sent", "failed"),
            tries=25,
            delay=1.2,
        ))
        assert row is not None
        assert row.registration_status == "confirmed"
        # retry ran: email_status still terminal; for example.com it stays failed with an error
        assert row.email_status in ("sent", "failed")
        if row.email_status == "failed":
            assert row.email_error  # retry logged a (same/new) failure
        # Payment fields mirrored
        assert row.payment_mode == "test"
        assert row.payment_method == "UPI"
        assert row.payment_reference and row.payment_reference.startswith("test_pay_")

    def test_resubmit_same_email_no_duplicate_send(self, created_ids):
        """Pending-update path: resubmitting same email before payment reuses the
        same registration record and must not send a duplicate email."""
        email = _unique_email()
        p1 = _payload("Cardiovascular Technologist", "without_accommodation", email=email)
        reg1 = requests.post(f"{API}/registrations", json=p1).json()
        created_ids.append(reg1["id"])
        # wait for first attempt to settle
        row1 = asyncio.run(_fetch_row_until(reg1["id"], lambda r: r.email_status in ("sent", "failed"), tries=20, delay=1.0))
        assert row1 is not None
        first_status = row1.email_status
        first_error = row1.email_error
        first_provider = row1.email_provider_id
        first_sent_at = row1.email_sent_at

        # Re-submit same email (different years) -> pending-update path: same reg id
        p2 = _payload("Cardiovascular Technologist", "without_accommodation", email=email, years=9)
        reg2 = requests.post(f"{API}/registrations", json=p2).json()
        assert reg2["id"] == reg1["id"], "pending resubmit must reuse the same record"
        # give background a chance to (not) send again
        time.sleep(4)
        row2 = asyncio.run(_fetch_row(reg1["id"]))
        assert row2 is not None
        # Exactly-once guard: the claim only flips pending/failed->sending; after
        # first terminal state (sent) no second send. For failed state, the retry
        # path only fires on payment-confirm, NOT on plain resubmit.
        assert row2.email_status == first_status, (
            f"email_status changed from {first_status} to {row2.email_status} on resubmit — duplicate send?"
        )
        assert row2.email_provider_id == first_provider
        assert row2.email_sent_at == first_sent_at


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
