"""Webhook + reconciliation + targeted-email-retry tests for the SICT payment flow.

Covers the production failure chain: a delegate pays but the browser never
reaches /verify, so the registration stays pending_payment with no SICT27 ID
and no emails.

- Razorpay webhook (payment.captured) confirms through the SAME core as
  /verify: issues the SICT27 ID exactly once, queues the emails, and is
  idempotent under repeated/delayed deliveries
- Invalid signature / unknown order / amount mismatch are safely rejected or
  ignored (registration untouched)
- /admin/reconcile-payments re-verifies paid-but-unconfirmed records with the
  gateway, preserves existing IDs, and honours dry_run
- /admin/retry-presentation-emails retries only pending/failed presentation
  emails, per recipient, skipping anything already sent

Runs in-process against the FastAPI app (httpx ASGI transport) so the
Razorpay client can be faked deterministically. All async tests share ONE
event loop so the Motor client is never bound to a dying loop.
"""
import asyncio
import functools
import hashlib
import hmac
import json
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / '.env')
os.environ.setdefault("ADMIN_TOKEN", "sict-preview-admin-token")
os.environ.setdefault("RAZORPAY_WEBHOOK_SECRET", "sict-preview-webhook-secret")
os.environ.setdefault("RAZORPAY_KEY_ID", "rzp_test_dummy")
os.environ.setdefault("RAZORPAY_KEY_SECRET", "dummy_secret")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

import server  # noqa: E402
import emailer  # noqa: E402

WEBHOOK_SECRET = os.environ["RAZORPAY_WEBHOOK_SECRET"]
ADMIN_TOKEN = os.environ["ADMIN_TOKEN"]

_LOOP = asyncio.new_event_loop()


def run_async(fn):
    """Run an async test on the module's single persistent event loop."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        return _LOOP.run_until_complete(fn(*args, **kwargs))
    return wrapper


async def _client():
    return AsyncClient(transport=ASGITransport(app=server.app), base_url="http://test")


def _reg_payload():
    email = f"TEST_webhook_{uuid.uuid4().hex[:8]}@example.com"
    return {
        "full_name": f"TEST Webhook {uuid.uuid4().hex[:6]}",
        "email": email,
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


async def _make_pending_reg(order_id=None, fee=590000, currency="INR"):
    order_id = order_id or f"order_TESTwh{uuid.uuid4().hex[:8]}"
    payload = _reg_payload()
    reg = server.Registration(**payload)
    doc = reg.model_dump()
    doc.update({"razorpay_order_id": order_id, "fee_amount": fee, "currency": currency,
                "payment_mode": "razorpay", "status": "pending_payment"})
    reg.razorpay_order_id = order_id
    reg.fee_amount = fee
    reg.currency = currency
    await server.db.registrations.insert_one(doc)
    return reg


def _signed_event(order_id, payment_id, amount=590000, currency="INR", method="upi"):
    event = {"event": "payment.captured",
             "payload": {"payment": {"entity": {
                 "id": payment_id, "order_id": order_id, "amount": amount,
                 "currency": currency, "status": "captured", "method": method}}}}
    raw = json.dumps(event).encode()
    sig = hmac.new(WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return raw, sig


class TestRazorpayWebhook:
    @run_async
    async def test_captured_payment_confirms_and_issues_id(self):
        reg = await _make_pending_reg()
        raw, sig = _signed_event(reg.razorpay_order_id, "pay_TESTcaptured1")
        async with await _client() as c:
            r = await c.post("/api/webhooks/razorpay", content=raw,
                             headers={"x-razorpay-signature": sig})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "confirmed", f"webhook body: {body}"
        assert body["registration_id"] and body["registration_id"].startswith("SICT27-")
        fresh = await server.get_reg(reg.id)
        assert fresh.status == "confirmed"
        assert fresh.pass_id == body["registration_id"]
        assert fresh.payment_id == "pay_TESTcaptured1"
        assert fresh.payment_method == "UPI"

    @run_async
    async def test_repeated_delivery_is_idempotent(self):
        reg = await _make_pending_reg()
        raw, sig = _signed_event(reg.razorpay_order_id, "pay_TESTcaptured2")
        async with await _client() as c:
            r1 = await c.post("/api/webhooks/razorpay", content=raw,
                              headers={"x-razorpay-signature": sig})
            r2 = await c.post("/api/webhooks/razorpay", content=raw,
                              headers={"x-razorpay-signature": sig})
        assert r1.json()["status"] == "confirmed"
        assert r2.json()["status"] == "already_confirmed"
        assert r1.json()["registration_id"] == r2.json()["registration_id"]
        fresh = await server.get_reg(reg.id)
        assert fresh.pass_id == r1.json()["registration_id"]
        assert fresh.payment_id == "pay_TESTcaptured2"

    @run_async
    async def test_invalid_signature_rejected(self):
        reg = await _make_pending_reg()
        raw, _ = _signed_event(reg.razorpay_order_id, "pay_TESTbad1")
        async with await _client() as c:
            r = await c.post("/api/webhooks/razorpay", content=raw,
                             headers={"x-razorpay-signature": "0" * 64})
        assert r.status_code == 400
        fresh = await server.get_reg(reg.id)
        assert fresh.status == "pending_payment" and fresh.pass_id is None

    @run_async
    async def test_missing_secret_fails_closed(self):
        raw, sig = _signed_event("order_TESTnosecret", "pay_TESTnosecret")
        saved = os.environ.pop("RAZORPAY_WEBHOOK_SECRET", None)
        try:
            async with await _client() as c:
                r = await c.post("/api/webhooks/razorpay", content=raw,
                                 headers={"x-razorpay-signature": sig})
        finally:
            if saved is not None:
                os.environ["RAZORPAY_WEBHOOK_SECRET"] = saved
        assert r.status_code == 503

    @run_async
    async def test_unknown_order_ignored(self):
        raw, sig = _signed_event("order_TESTunknown", "pay_TESTunknown")
        async with await _client() as c:
            r = await c.post("/api/webhooks/razorpay", content=raw,
                             headers={"x-razorpay-signature": sig})
        assert r.status_code == 200
        assert r.json()["status"] == "ignored"

    @run_async
    async def test_amount_mismatch_ignored(self):
        reg = await _make_pending_reg()
        raw, sig = _signed_event(reg.razorpay_order_id, "pay_TESTmismatch", amount=100)
        async with await _client() as c:
            r = await c.post("/api/webhooks/razorpay", content=raw,
                             headers={"x-razorpay-signature": sig})
        assert r.status_code == 200
        assert r.json()["status"] == "ignored"
        fresh = await server.get_reg(reg.id)
        assert fresh.status == "pending_payment" and fresh.pass_id is None

    @run_async
    async def test_non_captured_events_ignored(self):
        event = {"event": "refund.processed",
                 "payload": {"payment": {"entity": {"id": "pay_x", "order_id": "order_x"}}}}
        raw = json.dumps(event).encode()
        sig = hmac.new(WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
        async with await _client() as c:
            r = await c.post("/api/webhooks/razorpay", content=raw,
                             headers={"x-razorpay-signature": sig})
        assert r.status_code == 200
        assert r.json()["status"] == "ignored"


class FakeRazorpayClient:
    """Deterministic stand-in for the razorpay SDK client used by the
    reconciliation pass."""

    def __init__(self, orders):
        # orders: order_id -> {"status": ..., "payments": [payment dicts]}
        self._orders = orders

    @property
    def order(self):
        return self

    def payments(self, order_id):
        info = self._orders.get(order_id)
        if info is None:
            raise Exception("order not found")
        return list(info["payments"])

    def fetch(self, order_id):
        info = self._orders.get(order_id)
        if info is None:
            raise Exception("order not found")
        return {"id": order_id, "status": info["status"],
                "amount": info.get("amount", 590000), "currency": info.get("currency", "INR")}


class TestReconcilePayments:
    @run_async
    async def test_repairs_paid_but_unconfirmed_record(self):
        reg = await _make_pending_reg(order_id=f"order_TESTrec{uuid.uuid4().hex[:6]}")
        fake = FakeRazorpayClient({reg.razorpay_order_id: {
            "status": "paid",
            "payments": [{"id": "pay_TESTrec1", "order_id": reg.razorpay_order_id,
                          "amount": 590000, "currency": "INR", "status": "captured",
                          "method": "netbanking"}]}})
        saved = server.razorpay_client
        server.razorpay_client = lambda: fake
        try:
            async with await _client() as c:
                r = await c.post("/api/admin/reconcile-payments",
                                 headers={"x-admin-token": ADMIN_TOKEN})
        finally:
            server.razorpay_client = saved
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["repaired"] == 1
        entry = next(e for e in body["results"] if e["id"] == reg.id)
        assert entry["result"] == "confirmed"
        assert entry["registration_id"].startswith("SICT27-")
        fresh = await server.get_reg(reg.id)
        assert fresh.status == "confirmed"
        assert fresh.pass_id == entry["registration_id"]
        assert fresh.payment_id == "pay_TESTrec1"
        assert fresh.payment_method == "Net Banking"

    @run_async
    async def test_preserves_existing_id_and_is_idempotent(self):
        reg = await _make_pending_reg(order_id=f"order_TESTrec{uuid.uuid4().hex[:6]}")
        existing_id = "SICT27-KEEP00"
        await server.db.registrations.update_one({"id": reg.id}, {"$set": {"pass_id": existing_id}})
        fake = FakeRazorpayClient({reg.razorpay_order_id: {
            "status": "paid",
            "payments": [{"id": "pay_TESTrec2", "order_id": reg.razorpay_order_id,
                          "amount": 590000, "currency": "INR", "status": "captured",
                          "method": "upi"}]}})
        saved = server.razorpay_client
        server.razorpay_client = lambda: fake
        try:
            async with await _client() as c:
                r1 = await c.post("/api/admin/reconcile-payments",
                                  headers={"x-admin-token": ADMIN_TOKEN})
                r2 = await c.post("/api/admin/reconcile-payments",
                                  headers={"x-admin-token": ADMIN_TOKEN})
        finally:
            server.razorpay_client = saved
        entry1 = next(e for e in r1.json()["results"] if e["id"] == reg.id)
        assert entry1["result"] == "confirmed" and entry1["registration_id"] == existing_id
        fresh = await server.get_reg(reg.id)
        assert fresh.pass_id == existing_id
        # second run: the registration is now confirmed -> outside the query
        assert all(e["id"] != reg.id for e in r2.json()["results"])
        assert r2.json()["repaired"] == 0

    @run_async
    async def test_dry_run_changes_nothing(self):
        reg = await _make_pending_reg(order_id=f"order_TESTrec{uuid.uuid4().hex[:6]}")
        fake = FakeRazorpayClient({reg.razorpay_order_id: {
            "status": "paid",
            "payments": [{"id": "pay_TESTrec3", "order_id": reg.razorpay_order_id,
                          "amount": 590000, "currency": "INR", "status": "captured"}]}})
        saved = server.razorpay_client
        server.razorpay_client = lambda: fake
        try:
            async with await _client() as c:
                r = await c.post("/api/admin/reconcile-payments?dry_run=true",
                                 headers={"x-admin-token": ADMIN_TOKEN})
        finally:
            server.razorpay_client = saved
        entry = next(e for e in r.json()["results"] if e["id"] == reg.id)
        assert entry["result"] == "would_confirm"
        fresh = await server.get_reg(reg.id)
        assert fresh.status == "pending_payment" and fresh.pass_id is None

    @run_async
    async def test_still_pending_reported_not_confirmed(self):
        reg = await _make_pending_reg(order_id=f"order_TESTrec{uuid.uuid4().hex[:6]}")
        fake = FakeRazorpayClient({reg.razorpay_order_id: {
            "status": "created",
            "payments": [{"id": "pay_TESTrec4", "order_id": reg.razorpay_order_id,
                          "amount": 590000, "currency": "INR", "status": "created"}]}})
        saved = server.razorpay_client
        server.razorpay_client = lambda: fake
        try:
            async with await _client() as c:
                r = await c.post("/api/admin/reconcile-payments",
                                 headers={"x-admin-token": ADMIN_TOKEN})
        finally:
            server.razorpay_client = saved
        entry = next(e for e in r.json()["results"] if e["id"] == reg.id)
        assert entry["result"] == "still_pending"
        fresh = await server.get_reg(reg.id)
        assert fresh.status == "pending_payment"

    @run_async
    async def test_amount_mismatch_not_confirmed(self):
        reg = await _make_pending_reg(order_id=f"order_TESTrec{uuid.uuid4().hex[:6]}")
        fake = FakeRazorpayClient({reg.razorpay_order_id: {
            "status": "paid",
            "payments": [{"id": "pay_TESTrec5", "order_id": reg.razorpay_order_id,
                          "amount": 100, "currency": "INR", "status": "captured"}]}})
        saved = server.razorpay_client
        server.razorpay_client = lambda: fake
        try:
            async with await _client() as c:
                r = await c.post("/api/admin/reconcile-payments",
                                 headers={"x-admin-token": ADMIN_TOKEN})
        finally:
            server.razorpay_client = saved
        entry = next(e for e in r.json()["results"] if e["id"] == reg.id)
        assert entry["result"] == "amount_mismatch"
        fresh = await server.get_reg(reg.id)
        assert fresh.status == "pending_payment" and fresh.pass_id is None

    @run_async
    async def test_requires_admin_token(self):
        async with await _client() as c:
            r = await c.post("/api/admin/reconcile-payments")
        assert r.status_code == 403


class TestPresentationEmailRetry:
    @run_async
    async def test_retries_only_failed_emails_per_recipient(self):
        sub = server.Presentation(
            email=f"TEST_presentretry_{uuid.uuid4().hex[:6]}@example.com",
            full_name="TEST Presenter", designation="Technologist",
            hospital="Test Hospital", place="Vijayawada", state="Andhra Pradesh",
            mobile="9876543210", whatsapp="9876543210", registered="not_yet",
            international="no", presentation_title="Testing the email retry path",
            remarks="", file=None, storage_path="", storage_status="synced",
            mirror_status="synced", email_status="failed", email_error="boom",
            admin_email_status="sent").model_dump()
        await server.db.presentations.insert_one(sub)
        sent = []

        async def fake_send_email(**kwargs):
            pid = f"prov_{len(sent) + 1}"
            sent.append({**kwargs, "_pid": pid})
            return pid

        saved = emailer.send_email
        emailer.send_email = fake_send_email
        try:
            async with await _client() as c:
                r = await c.post("/api/admin/retry-presentation-emails",
                                 headers={"x-admin-token": ADMIN_TOKEN})
        finally:
            emailer.send_email = saved
        assert r.status_code == 200, r.text
        entry = next(e for e in r.json()["results"] if e["id"] == sub["id"])
        assert entry["delegate_status"] == "sent"
        assert "host_status" not in entry  # already sent - never resent
        mine = [s for s in sent if s["to"] == sub["email"]]
        assert len(mine) == 1  # other tests' leftover failed emails may also retry here
        assert mine[0]["reply_to"] == emailer.ADMIN_EMAIL
        fresh = await server.db.presentations.find_one({"id": sub["id"]}, {"_id": 0})
        assert fresh["email_status"] == "sent" and fresh["email_provider_id"] == mine[0]["_pid"]
        assert fresh["admin_email_status"] == "sent"

    @run_async
    async def test_skips_already_sent(self):
        sub = server.Presentation(
            email=f"TEST_presentskip_{uuid.uuid4().hex[:6]}@example.com",
            full_name="TEST Presenter Two", designation="Technologist",
            hospital="Test Hospital", place="Vijayawada", state="Andhra Pradesh",
            mobile="9876543210", whatsapp="9876543210", registered="not_yet",
            international="no", presentation_title="Already sent everywhere",
            remarks="", file=None, storage_path="", storage_status="synced",
            mirror_status="synced", email_status="sent",
            admin_email_status="sent").model_dump()
        await server.db.presentations.insert_one(sub)
        sent = []

        async def fake_send_email(**kwargs):
            if kwargs.get("to") == sub["email"]:
                sent.append(kwargs)
            return f"prov_skip_{len(sent)}"

        saved = emailer.send_email
        emailer.send_email = fake_send_email
        try:
            async with await _client() as c:
                r = await c.post("/api/admin/retry-presentation-emails",
                                 headers={"x-admin-token": ADMIN_TOKEN})
        finally:
            emailer.send_email = saved
        assert sent == []  # my submission is fully sent -> nothing retried for it
        assert all(e["id"] != sub["id"] for e in r.json()["results"])

    @run_async
    async def test_requires_admin_token(self):
        async with await _client() as c:
            r = await c.post("/api/admin/retry-presentation-emails")
        assert r.status_code == 403
