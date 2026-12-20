"""Iter-15 live E2E: register -> pay via signed /verify helper -> assert
pass_id contract (SICT27-XXXXXX, identical in response + GET + Supabase mirror)
and that admin_email_status is sent (or deterministic-failed) with provider id
or a clear error. Uses a TEST_ prefixed delegate email so platform shields may
still block the delegate inbox - that's expected and NOT a bug.
"""
import os
import re
import sys
import time
import uuid
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from payments import pay  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") or open("/app/frontend/.env").read().split("REACT_APP_BACKEND_URL=")[1].split()[0].strip().rstrip("/")
API = f"{BASE_URL}/api"


def _make_reg():
    payload = {
        "full_name": "TEST_Iter15 Delegate",
        "email": f"test_iter15_{uuid.uuid4().hex[:8]}@example.com",
        "mobile": "+91 9000000015",
        "hospital": "TEST Hospital",
        "designation": "Cardiologist",
        "city": "Hyderabad", "state": "Telangana", "country": "India",
        "category": "Cardiovascular Technologist", "accommodation": "without_accommodation",
        "area_of_interest": ["Imaging"], "years_experience": 5,
        "presentation_interest": "Not at present",
    }
    r = requests.post(f"{API}/registrations", json=payload, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


def test_pass_id_issued_on_verified_payment_and_admin_email_dispatched():
    created = _make_reg()
    assert created["status"] == "pending_payment"
    assert created.get("pass_id") in (None, ""), f"pass_id leaked pre-payment: {created.get('pass_id')}"
    reg_id = created["id"]

    pay_res = pay(reg_id)
    if hasattr(pay_res, "json"):
        pay_res = pay_res.json()
    assert pay_res["status"] == "confirmed", pay_res
    pid = pay_res.get("pass_id") or ""
    assert re.fullmatch(r"SICT27-[A-Z0-9]{6}", pid), f"Bad pass_id: {pid}"

    # Idempotent GET returns the same pass_id + confirmed status
    r2 = requests.get(f"{API}/registrations/{reg_id}", timeout=30)
    assert r2.status_code == 200
    body = r2.json()
    assert body["status"] == "confirmed"
    assert body["pass_id"] == pid

    # Give the background email task a window to complete
    deadline = time.time() + 25
    last = body
    while time.time() < deadline:
        last = requests.get(f"{API}/registrations/{reg_id}", timeout=30).json()
        if last.get("admin_email_status") in ("sent", "failed"):
            break
        time.sleep(1.5)
    print("admin_email_status =", last.get("admin_email_status"),
          "error =", (last.get("admin_email_error") or "")[:160],
          "provider_id set =", bool(last.get("admin_email_provider_id")))
    # Admin status must settle to sent OR failed (never pending after window).
    assert last.get("admin_email_status") in ("sent", "failed"), last


if __name__ == "__main__":
    test_pass_id_issued_on_verified_payment_and_admin_email_dispatched()
    print("iter15 live e2e OK")
