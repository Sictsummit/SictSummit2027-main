"""Additional gate test coverage: full pricing matrix + failed→success retry."""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import payments  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
load_dotenv(Path(__file__).resolve().parent.parent / '.env')

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    with open('/app/frontend/.env') as f:
        for line in f:
            if line.startswith('REACT_APP_BACKEND_URL='):
                BASE_URL = line.split('=', 1)[1].strip().rstrip('/')
                break
API = f"{BASE_URL}/api"


def _payload(category, accommodation, years=5):
    base = {
        "full_name": "TEST_Matrix", "hospital": "Test Hospital",
        "designation": "Tech", "category": category, "years_experience": years,
        "area_of_interest": ["Imaging"], "presentation_interest": "Not at present",
        "accommodation": accommodation, "city": "Vijayawada",
        "state": "Andhra Pradesh", "country": "India",
        "email": f"TEST_matrix_{uuid.uuid4().hex[:8]}@example.com",
        "mobile": "+919876543210",
    }
    # Student categories need 0 years and expect no experience field
    if category.startswith("Student"):
        base["years_experience"] = 0
    return base


@pytest.mark.parametrize("category,accommodation,expected_amount", [
    ("Cardiovascular Technologist", "without_accommodation", 590000),
    ("Cardiovascular Technologist", "with_accommodation", 944000),
    ("Student-Cardiovascular Technology", "without_accommodation", 236000),
    ("Student-Cardiovascular Technology", "with_accommodation", 944000),
    ("Doctor", "without_accommodation", 590000),
    ("Doctor", "with_accommodation", 944000),
    ("Nurse", "without_accommodation", 590000),
    ("Allied Healthcare Professionals", "without_accommodation", 590000),
    ("Others", "without_accommodation", 590000),
])
def test_pricing_matrix_and_checkout_flags(category, accommodation, expected_amount):
    reg = requests.post(f"{API}/registrations", json=_payload(category, accommodation)).json()
    assert reg.get("id"), reg
    ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
    assert ck.get("mode") in ("test", "razorpay"), ck
    assert ck.get("amount") == expected_amount, ck


def test_disabled_international_and_industry():
    # Industry Partner stays disabled; International Delegate now checks out in USD
    reg = requests.post(f"{API}/registrations", json=_payload("Industry Partner", "without_accommodation")).json()
    ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
    assert ck["mode"] == "disabled"


def test_failed_then_success_retry():
    reg = requests.post(f"{API}/registrations",
                        json=_payload("Cardiovascular Technologist", "without_accommodation")).json()
    rid = reg["id"]
    # First attempt: failure
    f = payments.pay(rid, "failure", "upi")
    assert f.status_code == 400, f.text
    cur = requests.get(f"{API}/registrations/{rid}").json()
    assert cur["status"] == "pending_payment"
    # Retry: success
    s = payments.pay(rid, "success", "upi")
    assert s.status_code == 200, s.text
    assert s.json().get("status") == "confirmed"
