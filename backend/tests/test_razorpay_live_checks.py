"""Iteration 7 extras: /api/event flag, Razorpay API cross-check, abandoned & failed email suppression."""
import base64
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


def _key():
    kid = os.environ.get('RAZORPAY_KEY_ID')
    ks = payments._key_secret()
    if not kid:
        # read from a backend process if not in env
        for pid in [p for p in os.listdir('/proc') if p.isdigit()]:
            try:
                with open(f'/proc/{pid}/environ', 'rb') as f:
                    for line in f.read().decode(errors='ignore').split('\0'):
                        if line.startswith('RAZORPAY_KEY_ID='):
                            kid = line.split('=', 1)[1]
                            break
                if kid:
                    break
            except Exception:
                continue
    return kid, ks


def _payload(category="Cardiovascular Technologist", accommodation="without_accommodation"):
    return {
        "full_name": "TEST_Iter7", "hospital": "Test Hospital",
        "designation": "Tech", "category": category, "years_experience": 5,
        "area_of_interest": ["Imaging"], "presentation_interest": "Not at present",
        "accommodation": accommodation, "city": "Vijayawada",
        "state": "Andhra Pradesh", "country": "India",
        "email": f"TEST_iter7_{uuid.uuid4().hex[:8]}@example.com",
        "mobile": "+919876543210",
    }


def test_event_payment_mode_razorpay_and_gate_flag():
    r_no = requests.get(f"{API}/event").json()
    assert r_no["payment_mode"] == "razorpay", r_no
    assert r_no["payments_public_blocked"] is False
    r_pub = requests.get(f"{API}/event", headers={"Origin": "https://www.sictians.com"}).json()
    assert r_pub["payment_mode"] == "razorpay"
    assert r_pub["payments_public_blocked"] is True


def test_public_origin_checkout_disabled():
    reg = requests.post(f"{API}/registrations", json=_payload()).json()
    ck = requests.post(f"{API}/registrations/{reg['id']}/checkout",
                       headers={"Origin": "https://www.sictians.com"}).json()
    assert ck["mode"] == "disabled"
    assert "soon" in ck.get("reason", "").lower()


def test_checkout_returns_real_razorpay_order_and_crosscheck():
    kid, ks = _key()
    assert kid and ks, "Razorpay keys must be available in backend env"
    reg = requests.post(f"{API}/registrations", json=_payload()).json()
    ck = requests.post(f"{API}/registrations/{reg['id']}/checkout").json()
    assert ck["mode"] == "razorpay"
    assert ck["order_id"].startswith("order_"), ck
    assert ck["amount"] == 590000
    # Cross-check directly on Razorpay API
    auth = base64.b64encode(f"{kid}:{ks}".encode()).decode()
    rz = requests.get(f"https://api.razorpay.com/v1/orders/{ck['order_id']}",
                      headers={"Authorization": f"Basic {auth}"})
    assert rz.status_code == 200, rz.text
    j = rz.json()
    assert j["amount"] == 590000
    assert j["currency"] == "INR"
    # the receipt ties the order to the registration internally; the public
    # Event Registration ID (SICT27-…) is only issued at confirmation
    assert j["receipt"] and len(j["receipt"]) <= 40, j


def test_successful_verify_confirms_registration():
    reg = requests.post(f"{API}/registrations", json=_payload()).json()
    rid = reg["id"]
    # the Event Registration ID is hidden until payment is confirmed
    assert reg["pass_id"] is None
    resp = payments.pay(rid, "success")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "confirmed"
    assert data["payment_mode"] == "razorpay"
    assert data["fee_amount"] == 590000
    # the ID is issued exactly once at confirmation and stays stable
    assert data["pass_id"] and data["pass_id"].startswith("SICT27-")
    # GET verifies persistence
    g = requests.get(f"{API}/registrations/{rid}").json()
    assert g["status"] == "confirmed"
    assert g["fee_amount"] == 590000
    assert g["pass_id"] == data["pass_id"]
    # a repeated verify (retry / refresh / duplicate notification) keeps the same ID
    resp2 = payments.pay(rid, "success")
    data2 = resp2.json() if hasattr(resp2, "json") else resp2
    if data2.get("mode") == "already":  # confirmed checkout returns the stored registration
        data2 = data2["reg"]
    assert data2["pass_id"] == data["pass_id"]


def test_failed_signature_rejected_no_emails():
    reg = requests.post(f"{API}/registrations", json=_payload()).json()
    rid = reg["id"]
    resp = payments.pay(rid, "failure")
    assert resp.status_code == 400
    assert "signature" in resp.text.lower()
    g = requests.get(f"{API}/registrations/{rid}").json()
    assert g["status"] == "pending_payment"
    assert g.get("email_status") in (None, "pending", "")
    assert g.get("admin_email_status") in (None, "pending", "")


def test_abandoned_checkout_pending_no_emails():
    reg = requests.post(f"{API}/registrations", json=_payload()).json()
    rid = reg["id"]
    ck = requests.post(f"{API}/registrations/{rid}/checkout").json()
    assert ck["mode"] == "razorpay"
    # the razorpay checkout response embeds no registration object — the
    # Event Registration ID cannot leak before payment
    assert "reg" not in ck
    # never call /verify
    g = requests.get(f"{API}/registrations/{rid}").json()
    assert g["status"] == "pending_payment"
    assert g["pass_id"] is None
    assert g.get("email_status") in (None, "pending", "")
    assert g.get("admin_email_status") in (None, "pending", "")


def test_test_pay_blocked_in_razorpay_mode():
    reg = requests.post(f"{API}/registrations", json=_payload()).json()
    r = requests.post(f"{API}/registrations/{reg['id']}/test-pay", json={"outcome": "success"})
    assert r.status_code == 400
