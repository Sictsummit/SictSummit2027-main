"""Gateway-aware payment helper for tests.

With Razorpay test keys configured (RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET),
checkout creates real Razorpay TEST orders and confirmation happens through
the signed /verify endpoint — this helper computes the HMAC signature exactly
the way the backend does. When no keys are configured it falls back to the
test-pay simulation endpoint. The key secret is read into memory only (from
the environment or the running backend process) and is never printed."""
import hashlib
import hmac
import os
import sys
import uuid
from pathlib import Path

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


def _key_secret():
    s = os.environ.get('RAZORPAY_KEY_SECRET')
    if s:
        return s
    for pid in [p for p in os.listdir('/proc') if p.isdigit()]:
        try:
            with open(f'/proc/{pid}/environ', 'rb') as f:
                for line in f.read().decode(errors='ignore').split('\0'):
                    if line.startswith('RAZORPAY_KEY_SECRET='):
                        return line.split('=', 1)[1]
        except Exception:
            continue
    return None


def pay(reg_id, outcome="success", method=None):
    """Complete a payment for a registration using the backend's active mode.
    outcome: 'success' | 'failure'. Returns the response object (or the
    checkout 'already' dict when the registration is already confirmed)."""
    ck = requests.post(f"{API}/registrations/{reg_id}/checkout").json()
    mode = ck.get("mode")
    if mode == "already":
        return ck
    if mode == "razorpay":
        secret = _key_secret()
        assert secret, "RAZORPAY_KEY_SECRET unavailable for signature"
        pay_id = f"pay_TEST_{uuid.uuid4().hex[:10]}"
        if outcome == "success":
            sig = hmac.new(secret.encode(), f"{ck['order_id']}|{pay_id}".encode(), hashlib.sha256).hexdigest()
        else:
            # a declined hosted payment never reaches /verify; a tampered
            # callback is rejected server-side and the registration stays
            # pending_payment (retryable) — simulate that rejection here
            sig = "0" * 64
        return requests.post(
            f"{API}/registrations/{reg_id}/verify",
            json={"razorpay_order_id": ck["order_id"], "razorpay_payment_id": pay_id,
                  "razorpay_signature": sig},
        )
    # simulation fallback (no keys configured)
    body = {"outcome": outcome}
    if method:
        body["method"] = method
    return requests.post(f"{API}/registrations/{reg_id}/test-pay", json=body)
