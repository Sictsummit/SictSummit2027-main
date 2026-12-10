"""Tests for the newly added registration features:
- Multi-select Area of Interest (checkboxes) + legacy single-string coercion
- 'Others' area of interest + mandatory area_other
- Case-presentation single-select (presentation_interest: Willing to Present /
  Need more details / Not at present)
- Inclusions/Exclusions present in delegate + admin email HTML
- Supabase mirror of multi-interests, area_other, presentation_interest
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
sys.path.insert(0, str(Path(__file__).resolve().parent))
import payments  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
load_dotenv(Path(__file__).resolve().parent.parent / '.env')

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine, AsyncSession  # noqa: E402
from models import RegistrationRow  # noqa: E402
from emailer import (  # noqa: E402
    REGISTRATION_INCLUSIONS, REGISTRATION_EXCLUSIONS,
    registration_email_html, admin_email_html, admin_email_subject,
)

_DB_URL = os.environ['DATABASE_URL'].replace('postgresql://', 'postgresql+asyncpg://')

def _mk_session():
    engine = create_async_engine(_DB_URL, connect_args={"statement_cache_size": 0})
    return engine, async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    with open('/app/frontend/.env') as f:
        for line in f:
            if line.startswith('REACT_APP_BACKEND_URL='):
                BASE_URL = line.split('=', 1)[1].strip().rstrip('/')
                break
API = f"{BASE_URL}/api"


def _uemail():
    return f"TEST_{uuid.uuid4().hex[:10]}@example.com"


def _payload(**overrides):
    base = {
        "full_name": "TEST Delegate",
        "hospital": "TEST Hospital",
        "designation": "Technologist",
        "category": "Cardiovascular Technologist",
        "years_experience": 5,
        "area_of_interest": ["Imaging"],
        "area_other": "",
        "presentation_interest": "Not at present",
        "accommodation": "without_accommodation",
        "city": "Vijayawada",
        "state": "Andhra Pradesh",
        "country": "India",
        "email": _uemail(),
        "mobile": "+919876543210",
    }
    base.update(overrides)
    return base


async def _fetch(reg_id, tries=20, delay=0.8):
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


# ---- multi-select Area of Interest ----
class TestMultiInterest:
    def test_multiple_interests_saved_and_mirrored(self):
        p = _payload(area_of_interest=["Imaging", "Others"], area_other="Cardiac AI Research")
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 200, r.text
        reg = r.json()
        assert reg["area_of_interest"] == ["Imaging", "Others"]
        row = asyncio.run(_fetch(reg["id"]))
        assert row is not None
        assert row.area_of_interest == "Imaging, Others"  # comma-joined text column
        so = row.selected_options
        assert so["area_of_interest"] == ["Imaging", "Others"]  # list preserved in JSON

    def test_single_interest_still_works(self):
        p = _payload(area_of_interest=["Calcium Modifications"])
        reg = requests.post(f"{API}/registrations", json=p).json()
        assert reg["area_of_interest"] == ["Calcium Modifications"]

    def test_empty_interests_rejected(self):
        r = requests.post(f"{API}/registrations", json=_payload(area_of_interest=[]))
        assert r.status_code == 422

    def test_invalid_interest_rejected(self):
        r = requests.post(f"{API}/registrations", json=_payload(area_of_interest=["NotAnOption"]))
        assert r.status_code == 422

    def test_legacy_single_string_coerced(self):
        """Records stored before multi-select hold one string — the API model
        must read them as a one-element list (earlier selections preserved)."""
        import server
        reg = server.reg_from_doc({"id": "x", "email": "a@b.com", "mobile": "+919876543210",
                                   "area_of_interest": "Imaging"})
        assert reg.area_of_interest == ["Imaging"]
        reg2 = server.reg_from_doc({"id": "x", "email": "a@b.com", "mobile": "+919876543210",
                                    "area_of_interest": ""})
        assert reg2.area_of_interest == []


# ---- 'Others' validator ----
class TestOthersValidator:
    def test_others_without_specify_rejected_422(self):
        p = _payload(area_of_interest=["Others"], area_other="")
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 422, r.text
        body = r.json()
        errs = str(body).lower()
        assert "area" in errs or "specialization" in errs or "specify" in errs

    def test_others_alongside_other_interests_requires_specify(self):
        p = _payload(area_of_interest=["Imaging", "Others"], area_other="")
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 422

    def test_others_with_specify_accepted_and_mirrored(self):
        p = _payload(area_of_interest=["Others"], area_other="Cardiac AI Research",
                     presentation_interest="Willing to Present")
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 200, r.text
        reg = r.json()
        assert reg["area_of_interest"] == ["Others"]
        assert reg["area_other"] == "Cardiac AI Research"
        assert reg["presentation_interest"] == "Willing to Present"
        row = asyncio.run(_fetch(reg["id"]))
        assert row is not None
        assert row.area_of_interest == "Others"
        assert row.area_other == "Cardiac AI Research"
        assert row.presentation_interest == "Willing to Present"

    def test_invalid_area_rejected(self):
        p = _payload(area_of_interest=["NotAnOption"])
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 422


# ---- case presentation (presentation_interest) validator ----
class TestPresentationValidator:
    def test_empty_presentation_rejected(self):
        p = _payload(presentation_interest="")
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 422

    def test_invalid_presentation_rejected(self):
        p = _payload(presentation_interest="Maybe")
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 422

    def test_legacy_yes_no_values_rejected(self):
        for legacy in ("Interested", "Not Interested"):
            r = requests.post(f"{API}/registrations", json=_payload(presentation_interest=legacy))
            assert r.status_code == 422, legacy

    def test_willing_to_present_persisted(self):
        p = _payload(presentation_interest="Willing to Present")
        r = requests.post(f"{API}/registrations", json=p).json()
        row = asyncio.run(_fetch(r["id"]))
        assert row.presentation_interest == "Willing to Present"

    def test_need_more_details_persisted(self):
        p = _payload(presentation_interest="Need more details")
        r = requests.post(f"{API}/registrations", json=p).json()
        row = asyncio.run(_fetch(r["id"]))
        assert row.presentation_interest == "Need more details"

    def test_not_at_present_persisted(self):
        p = _payload(presentation_interest="Not at present")
        r = requests.post(f"{API}/registrations", json=p).json()
        row = asyncio.run(_fetch(r["id"]))
        assert row.presentation_interest == "Not at present"


# ---- Email HTML content ----
class _MockReg:
    def __init__(self, **kw):
        self.pass_id = kw.get("pass_id", "SICT27-TESTXX")
        self.full_name = kw.get("full_name", "Dr Test Delegate")
        self.email = kw.get("email", "test@example.com")
        self.mobile = kw.get("mobile", "+919876543210")
        self.hospital = kw.get("hospital", "TEST Hospital")
        self.designation = kw.get("designation", "Technologist")
        self.category = kw.get("category", "Cardiovascular Technologist")
        self.accommodation = kw.get("accommodation", "with_accommodation")
        self.years_experience = kw.get("years_experience", 5)
        self.area_of_interest = kw.get("area_of_interest", ["Others"])
        self.area_other = kw.get("area_other", "Cardiac AI Research")
        self.presentation_interest = kw.get("presentation_interest", "Willing to Present")
        self.city = kw.get("city", "Vijayawada")
        self.state = kw.get("state", "Andhra Pradesh")
        self.country = kw.get("country", "India")
        self.status = kw.get("status", "confirmed")
        self.currency = "INR"
        self.fee_amount = 944000
        self.payment_method = "UPI"
        self.payment_id = "pay_test_1"
        self.created_at = "2027-01-15T10:00:00+00:00"


class TestEmailContent:
    def _pricing(self):
        return {"base": 800000, "tax_label": "GST", "tax_rate": 18, "tax_amount": 144000, "total": 944000}

    def test_delegate_email_has_all_inclusions(self):
        html = registration_email_html(_MockReg(), self._pricing())
        for item in REGISTRATION_INCLUSIONS:
            # content may be HTML-escaped (&ndash; etc.), so test key substrings
            key = item.split(" (")[0].split(" –")[0].split(" wherever")[0][:40]
            assert key in html, f"Missing inclusion in delegate email: {item}"
        assert "REGISTRATION INCLUSIONS" in html
        assert "REGISTRATION EXCLUSIONS" in html
        # Gala Dinner explicit check
        assert "Saturday Gala Dinner" in html

    def test_delegate_email_has_all_exclusions(self):
        html = registration_email_html(_MockReg(), self._pricing())
        for item in REGISTRATION_EXCLUSIONS:
            key = item.split(",")[0][:40]
            assert key in html, f"Missing exclusion in delegate email: {item}"

    def test_delegate_email_has_area_other_and_presentation(self):
        html = registration_email_html(_MockReg(), self._pricing())
        assert "Cardiac AI Research" in html  # area_other shown when Others selected
        assert "Area of Specialization" in html
        assert "Presentation Interest" in html
        assert "Willing to Present" in html
        # Registration id + name + category present
        assert "SICT27-TESTXX" in html
        assert "Dr Test Delegate" in html
        assert "Cardiovascular Technologist" in html

    def test_delegate_email_multi_interests(self):
        html = registration_email_html(
            _MockReg(area_of_interest=["Imaging", "Others"], area_other="Cardiac AI Research"),
            self._pricing(),
        )
        assert "Imaging, Others — Cardiac AI Research" in html

    def test_delegate_email_non_others_shows_area(self):
        html = registration_email_html(
            _MockReg(area_of_interest=["Imaging"], area_other=""),
            self._pricing(),
        )
        assert "Imaging" in html
        # 'Cardiac AI Research' must NOT be present when Others is not selected
        assert "Cardiac AI Research" not in html

    def test_delegate_email_legacy_string_interest(self):
        html = registration_email_html(_MockReg(area_of_interest="Imaging", area_other=""), self._pricing())
        assert "Imaging" in html

    def test_admin_email_has_inclusions_exclusions_and_fields(self):
        html = admin_email_html(_MockReg(), self._pricing())
        assert "REGISTRATION INCLUSIONS" in html
        assert "REGISTRATION EXCLUSIONS" in html
        assert "Saturday Gala Dinner" in html
        for item in REGISTRATION_EXCLUSIONS:
            assert item.split(",")[0][:40] in html
        assert "Cardiac AI Research" in html
        assert "Area of Specialization" in html
        assert "Presentation Interest" in html
        assert "Willing to Present" in html
        assert "SICT27-TESTXX" in html
        # subject contains pass id + name
        sub = admin_email_subject(_MockReg())
        assert "SICT27-TESTXX" in sub and "Dr Test Delegate" in sub

    def test_admin_email_case_presentation_values(self):
        for value in ("Willing to Present", "Need more details", "Not at present"):
            html = admin_email_html(
                _MockReg(presentation_interest=value, area_of_interest=["Imaging"], area_other=""),
                self._pricing(),
            )
            assert value in html, value
            assert "Imaging" in html


# ---- Full flow: Others + case presentation end-to-end with Supabase verification ----
class TestFullFlowOthersInterested:
    def test_full_flow_others_willing_persisted_and_confirmed(self):
        p = _payload(
            area_of_interest=["Others"],
            area_other="Cardiac AI Research",
            presentation_interest="Willing to Present",
            category="Cardiovascular Technologist",
            accommodation="with_accommodation",
        )
        reg = requests.post(f"{API}/registrations", json=p).json()
        assert reg["status"] == "pending_payment"
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
        assert ck["amount"] == 944000
        pay = payments.pay(reg['id'], "success", "upi").json()
        assert pay["status"] == "confirmed"
        assert pay["fee_amount"] == 944000
        # Mongo echo
        api_reg = requests.get(f"{API}/registrations/{reg['id']}").json()
        assert api_reg["area_of_interest"] == ["Others"]
        assert api_reg["area_other"] == "Cardiac AI Research"
        assert api_reg["presentation_interest"] == "Willing to Present"
        # Supabase mirror (poll for background mirror)
        async def _wait():
            engine, Session = _mk_session()
            try:
                for _ in range(30):
                    async with Session() as s:
                        r = (await s.execute(select(RegistrationRow).where(RegistrationRow.id == reg["id"]))).scalar_one_or_none()
                        if r is not None and r.registration_status == "confirmed":
                            return r
                    await asyncio.sleep(1.0)
                return r
            finally:
                await engine.dispose()
        row = asyncio.run(_wait())
        assert row is not None
        assert row.area_of_interest == "Others"
        assert row.area_other == "Cardiac AI Research"
        assert row.presentation_interest == "Willing to Present"
        assert row.registration_status == "confirmed"
        assert row.total_amount == 944000


# ---- Student with-accommodation pricing (organizer-confirmed ₹8,000 + 18% GST) ----
class TestStudentWithAccommodation:
    def test_student_both_options_priced(self):
        r = requests.get(f"{API}/event").json()
        student = next(c for c in r["categories"] if c["name"] == "Student-Cardiovascular Technology")
        pricing = {p["accommodation"]: p for p in student["pricing"]}
        assert pricing["without_accommodation"]["total"] == 236000
        assert pricing["with_accommodation"]["total"] == 944000

    def test_student_with_acc_checkout_and_confirm(self):
        p = _payload(category="Student-Cardiovascular Technology",
                     accommodation="with_accommodation", years=0)
        reg = requests.post(f"{API}/registrations", json=p)
        assert reg.status_code == 200, reg.text
        reg = reg.json()
        assert reg["accommodation"] == "with_accommodation"
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
        assert ck["amount"] == 944000
        assert ck["breakdown"]["base"] == 800000
        assert ck["breakdown"]["tax_amount"] == 144000
        pay = payments.pay(reg['id'], "success", "upi").json()
        assert pay["status"] == "confirmed"
        assert pay["fee_amount"] == 944000


# ---- International Delegate: USD checkout in Razorpay Test Mode ----
class TestInternationalDelegateUSD:
    def test_usd_pricing_published(self):
        r = requests.get(f"{API}/event").json()
        intl = next(c for c in r["categories"] if c["name"] == "International Delegate")
        assert intl["checkout_enabled"] is True
        pr = {p["accommodation"]: p for p in intl["pricing"]}
        assert pr["with_accommodation"]["total"] == 23600 and pr["with_accommodation"]["currency"] == "USD"
        assert pr["without_accommodation"]["total"] == 17700 and pr["without_accommodation"]["currency"] == "USD"

    def test_usd_order_created_server_side_and_confirmed(self):
        reg = requests.post(f"{API}/registrations", json=_payload(
            category="International Delegate", accommodation="with_accommodation",
            state="Texas", country="United States")).json()
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
        assert ck["mode"] == "razorpay"
        assert ck["currency"] == "USD"
        assert ck["amount"] == 23600
        assert ck["order_id"].startswith("order_")
        # cross-check the order on Razorpay's side (currency + amount)
        import os as _os
        from payments import _key_secret
        key_id = _os.environ.get("RAZORPAY_KEY_ID")
        secret = _key_secret()
        if key_id and secret:
            o = requests.get(f"https://api.razorpay.com/v1/orders/{ck['order_id']}", auth=(key_id, secret)).json()
            assert o["amount"] == 23600 and o["currency"] == "USD"
        pay = payments.pay(reg['id'], "success")
        assert pay.status_code == 200, pay.text
        fin = pay.json()
        assert fin["status"] == "confirmed" and fin["fee_amount"] == 23600

    def test_usd_without_accommodation_total(self):
        reg = requests.post(f"{API}/registrations", json=_payload(
            category="International Delegate", accommodation="without_accommodation",
            state="Texas", country="United States")).json()
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
        assert ck["amount"] == 17700 and ck["currency"] == "USD"

    def test_public_origin_still_blocked_for_usd(self):
        reg = requests.post(f"{API}/registrations", json=_payload(
            category="International Delegate", accommodation="without_accommodation",
            state="Texas", country="United States"),
            headers={"Origin": "https://www.sictians.com"}).json()
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout",
                           headers={"Origin": "https://www.sictians.com"}).json()
        assert ck["mode"] == "disabled"
        assert "Online payments will open soon." in ck["reason"]


# ---- New categories: confirmed standard pricing (With 9,440 / Without 5,900) ----
class TestNewCategories:
    @pytest.mark.parametrize("name,acc,expected", [
        ("Doctor", "with_accommodation", 944000),
        ("Doctor", "without_accommodation", 590000),
        ("Nurse", "with_accommodation", 944000),
        ("Nurse", "without_accommodation", 590000),
        ("Allied Healthcare Professionals", "with_accommodation", 944000),
        ("Allied Healthcare Professionals", "without_accommodation", 590000),
        ("Others", "with_accommodation", 944000),
        ("Others", "without_accommodation", 590000),
    ])
    def test_registration_and_checkout_amount(self, name, acc, expected):
        p = _payload(category=name, accommodation=acc)
        r = requests.post(f"{API}/registrations", json=p)
        assert r.status_code == 200, r.text
        reg = r.json()
        assert reg["category"] == name
        assert reg["accommodation"] == acc
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout")
        assert ck.status_code == 200
        body = ck.json()
        assert body["mode"] in ("test", "razorpay")
        assert body["amount"] == expected
        assert body["currency"] == "INR"
