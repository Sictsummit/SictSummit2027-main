"""ID-issuance contract tests for the SICT27 payment flow.

Verifies:
- pass_id is None and NOT returned before payment verification
- After a verified Razorpay TEST payment the registration gets a SICT27-XXXXXX
  pass_id and the public GET returns it
- Repeated /verify calls return the SAME pass_id (idempotent — no duplicates)
- A tampered/failed /verify leaves pass_id None and registration pending_payment
"""
import os
import re
import uuid
from pathlib import Path

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest
import requests

from payments import pay, API  # noqa: E402


def _make_reg():
    payload = {
        "full_name": f"TEST_PayFlow_{uuid.uuid4().hex[:6]}",
        "email": f"TEST_payflow_{uuid.uuid4().hex[:6]}@example.com",
        "mobile": "+919876543210",
        "designation": "Technologist",
        "hospital": "Test Hospital",
        "city": "Vijayawada",
        "state": "Andhra Pradesh",
        "country": "India",
        "category": "Cardiovascular Technologist",
        "accommodation": "without_accommodation",
        "years_experience": 3,
        "area_of_interest": ["Imaging"],
        "area_other": "",
        "presentation_interest": "Not at present",
    }
    r = requests.post(f"{API}/registrations", json=payload)
    assert r.status_code == 200, r.text
    return r.json()


class TestPassIdContract:
    def test_pass_id_absent_before_payment(self):
        reg = _make_reg()
        reg_id = reg["id"]
        # The create response must not leak a pass_id
        assert reg.get("pass_id") in (None, ""), f"pass_id leaked on create: {reg.get('pass_id')}"
        assert reg.get("status") == "pending_payment"

        # GET on the public endpoint must not contain pass_id for pending
        g = requests.get(f"{API}/registrations/{reg_id}").json()
        assert g.get("status") == "pending_payment"
        assert "pass_id" not in g or g.get("pass_id") in (None, ""), f"GET leaked pass_id: {g}"

    def test_pass_id_issued_on_verified_payment(self):
        reg = _make_reg()
        reg_id = reg["id"]
        resp = pay(reg_id, outcome="success")
        assert resp.status_code == 200, getattr(resp, "text", resp)
        data = resp.json()
        pid = data.get("pass_id") or data.get("reg", {}).get("pass_id")
        assert pid, f"No pass_id after verified payment: {data}"
        assert re.match(r"^SICT27-[A-Z0-9]{6}$", pid), f"Bad pass_id format: {pid}"

        # GET should now show status=confirmed with the same pass_id
        g = requests.get(f"{API}/registrations/{reg_id}").json()
        assert g.get("status") == "confirmed"
        assert g.get("pass_id") == pid

    def test_repeated_verify_returns_same_pass_id(self):
        reg = _make_reg()
        reg_id = reg["id"]
        r1 = pay(reg_id, outcome="success")
        assert r1.status_code == 200
        pid1 = r1.json().get("pass_id") or r1.json().get("reg", {}).get("pass_id")
        assert pid1

        # Second attempt — should be idempotent (either 200 "already" or same pass_id)
        r2 = pay(reg_id, outcome="success")
        if hasattr(r2, "status_code"):
            body = r2.json()
        else:
            body = r2
        pid2 = (
            body.get("pass_id")
            or body.get("reg", {}).get("pass_id")
            or body.get("registration", {}).get("pass_id")
        )
        # Even if API returns 'already' without pass_id in body, GET must still show the same one
        g = requests.get(f"{API}/registrations/{reg_id}").json()
        assert g.get("pass_id") == pid1, f"pass_id changed on re-verify: {pid1} -> {g.get('pass_id')}"
        if pid2:
            assert pid2 == pid1

    def test_tampered_verify_leaves_pending_and_no_pass_id(self):
        reg = _make_reg()
        reg_id = reg["id"]
        # outcome='failure' sends a zeroed signature — must be rejected
        resp = pay(reg_id, outcome="failure")
        # Backend rejects with non-200 and keeps pending_payment
        assert resp.status_code in (400, 401, 403, 422), resp.text
        g = requests.get(f"{API}/registrations/{reg_id}").json()
        assert g.get("status") == "pending_payment"
        assert g.get("pass_id") in (None, "")
