"""Regression tests for SICT National Summit registration & payment API."""
import os
import uuid
import sys
import requests
import pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import payments  # noqa: E402

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/') if os.environ.get('REACT_APP_BACKEND_URL') else None
if not BASE_URL:
    # Fallback: read frontend/.env
    with open('/app/frontend/.env') as f:
        for line in f:
            if line.startswith('REACT_APP_BACKEND_URL='):
                BASE_URL = line.split('=', 1)[1].strip().rstrip('/')
                break

API = f"{BASE_URL}/api"


def _unique_email():
    return f"TEST_{uuid.uuid4().hex[:10]}@example.com"


def _payload(category, accommodation, email=None, years=5):
    return {
        "full_name": "TEST Delegate",
        "hospital": "Test Hospital",
        "designation": "Technologist",
        "category": category,
        "years_experience": years,
        "area_of_interest": ["Imaging"],
        "area_other": "",
        "presentation_interest": "Not at present",
        "accommodation": accommodation,
        "city": "Vijayawada",
        "state": "Andhra Pradesh",
        "country": "India",
        "email": email or _unique_email(),
        "mobile": "+919876543210",
    }


# -- Event config ----
class TestEventConfig:
    def test_event_config_shape(self):
        r = requests.get(f"{API}/event")
        assert r.status_code == 200
        data = r.json()
        cats = {c["name"]: c for c in data["categories"]}
        assert "Student-Cardiovascular Technology" in cats
        student = cats["Student-Cardiovascular Technology"]
        assert student["requires_accommodation"] is True
        # Both options for students (organizer-confirmed): without Rs2,360 / with Rs9,440
        pricing = {p["accommodation"]: p for p in student["pricing"]}
        assert pricing["without_accommodation"]["total"] == 236000
        assert pricing["without_accommodation"]["enabled"] is True
        assert pricing["with_accommodation"]["total"] == 944000
        assert pricing["with_accommodation"]["enabled"] is True
        assert len(student["pricing"]) == 2

    def test_disabled_categories(self):
        r = requests.get(f"{API}/event").json()
        cats = {c["name"]: c for c in r["categories"]}
        # International Delegate now checks out in USD (public origins stay blocked by the gate)
        intl = cats["International Delegate"]
        assert intl["checkout_enabled"] is True
        intl_p = {p["accommodation"]: p for p in intl["pricing"]}
        assert intl_p["with_accommodation"]["total"] == 23600
        assert intl_p["without_accommodation"]["total"] == 17700
        assert intl_p["with_accommodation"]["currency"] == "USD"
        assert cats["Industry Partner"]["checkout_enabled"] is False
        # new categories (Doctor/Nurse/Allied/Others) use the confirmed standard pricing
        for name in ("Doctor", "Nurse", "Allied Healthcare Professionals", "Others"):
            assert cats[name]["checkout_enabled"] is True
            assert cats[name]["requires_accommodation"] is True
            pricing = {p["accommodation"]: p for p in cats[name]["pricing"]}
            assert pricing["with_accommodation"]["total"] == 944000
            assert pricing["without_accommodation"]["total"] == 590000


# -- Registration + Checkout amount matrix ----
@pytest.mark.parametrize("category,acc,expected_total", [
    ("Cardiovascular Technologist", "with_accommodation", 944000),
    ("Cardiovascular Technologist", "without_accommodation", 590000),
    ("Spouse", "with_accommodation", 944000),
    ("Spouse", "without_accommodation", 590000),
    ("Student-Cardiovascular Technology", "without_accommodation", 236000),
    ("Student-Cardiovascular Technology", "with_accommodation", 944000),
])
def test_checkout_amount(category, acc, expected_total):
    r = requests.post(f"{API}/registrations", json=_payload(category, acc))
    assert r.status_code == 200, r.text
    reg = r.json()
    assert reg["status"] == "pending_payment"
    ck = requests.post(f"{API}/registrations/{reg['id']}/checkout")
    assert ck.status_code == 200
    body = ck.json()
    assert body["mode"] in ("test", "razorpay")
    assert body["amount"] == expected_total
    assert body["breakdown"]["total"] == expected_total
    assert body["currency"] == "INR"


# -- Full flow student without accommodation ----
class TestStudentFullFlow:
    def test_student_without_acc_full_flow(self):
        email = _unique_email()
        p = _payload("Student-Cardiovascular Technology", "without_accommodation", email=email, years=0)
        r = requests.post(f"{API}/registrations", json=p).json()
        ck = requests.post(f"{API}/registrations/{r['id']}/checkout").json()
        assert ck["amount"] == 236000
        assert ck["breakdown"]["base"] == 200000
        assert ck["breakdown"]["tax_amount"] == 36000
        # Pay success (gateway-aware helper — real Razorpay test order when keys are set)
        pay = payments.pay(r['id'], "success", "upi")
        assert pay.status_code == 200
        confirmed = pay.json()
        assert confirmed["status"] == "confirmed"
        assert confirmed["fee_amount"] == 236000
        assert confirmed["category"] == "Student-Cardiovascular Technology"
        assert confirmed["accommodation"] == "without_accommodation"


# -- Duplicate handling ----
class TestDuplicate:
    def test_same_selection_viewpass_different_flagged(self):
        email = _unique_email()
        # First: student without_acc (the only student option), pay
        p1 = _payload("Student-Cardiovascular Technology", "without_accommodation", email=email, years=0)
        r1 = requests.post(f"{API}/registrations", json=p1).json()
        payments.pay(r1['id'], "success", "upi")
        # Re-submit same selection
        same = requests.post(f"{API}/registrations", json=p1).json()
        assert same["already_confirmed"] is True
        assert same["different_selection"] is False
        assert same["id"] == r1["id"]
        # Different category
        p2 = _payload("Spouse", "without_accommodation", email=email)
        diff = requests.post(f"{API}/registrations", json=p2).json()
        assert diff["already_confirmed"] is True
        assert diff["different_selection"] is True
        # original record unchanged
        orig = requests.get(f"{API}/registrations/{r1['id']}").json()
        assert orig["category"] == "Student-Cardiovascular Technology"
        assert orig["accommodation"] == "without_accommodation"
        assert orig["fee_amount"] == 236000

    def test_laya_record_consistency(self):
        # The customer case record — should be unchanged
        p = _payload("Spouse", "without_accommodation", email="layapolavarapu121@gmail.com")
        r = requests.post(f"{API}/registrations", json=p).json()
        if r.get("already_confirmed"):
            # must be flagged different (laya is CVT without_acc paid)
            assert r["different_selection"] is True
            assert r["fee_amount"] == 590000
            assert r["category"] == "Cardiovascular Technologist"


# -- Failure & retry ----
class TestFailureRetry:
    def test_failure_then_retry(self):
        p = _payload("Cardiovascular Technologist", "without_accommodation")
        r = requests.post(f"{API}/registrations", json=p).json()
        # A declined/dismissed payment never verifies — the callback is rejected
        # server-side and the registration stays pending_payment (retryable)
        fail = payments.pay(r['id'], "failure")
        assert fail.status_code == 400
        cur = requests.get(f"{API}/registrations/{r['id']}").json()
        assert cur["status"] == "pending_payment"
        # Retry same reg
        retry = payments.pay(r['id'], "success")
        assert retry.status_code == 200
        assert retry.json()["status"] == "confirmed"
