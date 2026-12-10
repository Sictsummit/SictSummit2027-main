"""Public payments gate: visitors from the production site origins
(www.sictians.com / sictians.com) can browse and register but payment-order
creation is blocked with 'Online payments will open soon.' until live checkout
is enabled. The review/preview origin is NOT blocked — Razorpay Test Mode
works there."""
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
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

WWW = "https://www.sictians.com"
APEX = "https://sictians.com"
BLOCK_NOTICE = "Online payments will open soon."


def _payload(**kw):
    base = {
        "full_name": "Gate Test Delegate", "hospital": "Test Hospital", "designation": "Technologist",
        "category": "Cardiovascular Technologist", "years_experience": 2,
        "area_of_interest": ["Imaging"], "presentation_interest": "Not at present",
        "accommodation": "without_accommodation", "city": "Vijayawada",
        "state": "Andhra Pradesh", "country": "India",
        "email": f"gate_{uuid.uuid4().hex[:8]}@example.com", "mobile": "+919876543210",
    }
    base.update(kw)
    return base


class TestEventFlag:
    def test_preview_no_origin_not_blocked(self):
        r = requests.get(f"{API}/event")
        assert r.status_code == 200
        assert r.json()["payments_public_blocked"] is False

    def test_www_origin_blocked(self):
        r = requests.get(f"{API}/event", headers={"Origin": WWW})
        assert r.json()["payments_public_blocked"] is True

    def test_apex_origin_blocked(self):
        r = requests.get(f"{API}/event", headers={"Origin": APEX})
        assert r.json()["payments_public_blocked"] is True

    def test_other_origin_not_blocked(self):
        r = requests.get(f"{API}/event", headers={"Origin": "https://other-site.example.com"})
        assert r.json()["payments_public_blocked"] is False


class TestCheckoutBlocked:
    def _make_reg(self, headers=None):
        r = requests.post(f"{API}/registrations", json=_payload(), headers=headers or {})
        assert r.status_code == 200, r.text
        return r.json()

    def test_registration_still_allowed_from_public_origin(self):
        reg = self._make_reg(headers={"Origin": WWW})
        assert reg["status"] == "pending_payment"

    def test_checkout_blocked_from_www(self):
        reg = self._make_reg(headers={"Origin": WWW})
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout", headers={"Origin": WWW}).json()
        assert ck["mode"] == "disabled"
        assert BLOCK_NOTICE in ck["reason"]

    def test_checkout_blocked_from_apex(self):
        reg = self._make_reg(headers={"Origin": APEX})
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout", headers={"Origin": APEX}).json()
        assert ck["mode"] == "disabled"
        assert BLOCK_NOTICE in ck["reason"]

    def test_checkout_still_works_without_public_origin(self):
        reg = self._make_reg()
        ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
        assert ck["mode"] in ("test", "razorpay")
        assert ck["amount"] == 590000

    def test_test_pay_blocked_from_www(self):
        reg = self._make_reg(headers={"Origin": WWW})
        r = requests.post(f"{API}/registrations/{reg['id']}/test-pay",
                          json={"outcome": "success", "method": "upi"}, headers={"Origin": WWW})
        assert r.status_code == 403
        assert BLOCK_NOTICE in r.json()["detail"]

    def test_verify_blocked_from_www(self):
        reg = self._make_reg(headers={"Origin": WWW})
        r = requests.post(f"{API}/registrations/{reg['id']}/verify",
                          json={"razorpay_order_id": "order_x", "razorpay_payment_id": "pay_x",
                                "razorpay_signature": "sig"}, headers={"Origin": WWW})
        assert r.status_code == 403
        assert BLOCK_NOTICE in r.json()["detail"]
