import asyncio
import hashlib
import hmac
import json
import logging
import os
import random
import re
import string
import uuid
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

from bson import ObjectId
from dotenv import load_dotenv
import supabase_storage
from fastapi import BackgroundTasks, FastAPI, APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator, ValidationInfo
from pymongo import ASCENDING, IndexModel
from pymongo.errors import DuplicateKeyError

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]


def _presentation_bucket() -> AsyncIOMotorGridFSBucket:
    """Build per call: motor pins the IO loop at construction, so a module-level
    bucket would bind the wrong loop in scripts/tools that import this module."""
    return AsyncIOMotorGridFSBucket(db, bucket_name="presentations_fs")

PASS_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"

import emailer
from database import upsert_registration

# ---------------------------------------------------------------------------
# Pricing configuration - organizer-adjustable
# GST/IGST rate confirmed at 18% (override via GST_RATE env).
# ---------------------------------------------------------------------------
INR, USD = "INR", "USD"
GST_RATE = float(os.environ.get('GST_RATE', '18'))

# Categories that do NOT get the accommodation choice
ACCOMMODATION_EXEMPT = []

def _standard_pricing() -> list:
    """Organizer-confirmed standard pricing: With ₹8,000 + 18% GST = ₹9,440 ·
    Without ₹5,000 + 18% GST = ₹5,900."""
    return [
        {"id": "with_accommodation", "label": "With Accommodation", "amount": 800000, "currency": INR, "enabled": True},
        {"id": "without_accommodation", "label": "Without Accommodation", "amount": 500000, "currency": INR, "enabled": True},
    ]


FEE_RULES = {
    "Cardiovascular Technologist": _standard_pricing(),
    "Spouse": _standard_pricing(),
    # Student: both options (organizer-confirmed) -
    # Without ₹2,000 + 18% GST = ₹2,360 · With ₹8,000 + 18% GST = ₹9,440
    "Student-Cardiovascular Technology": [
        {"id": "without_accommodation", "label": "Without Accommodation", "amount": 200000, "currency": INR, "enabled": True},
        {"id": "with_accommodation", "label": "With Accommodation", "amount": 800000, "currency": INR, "enabled": True},
    ],
    # International Delegate: USD 236 (with) / USD 177 (without), inclusive of 18% IGST -
    # orders are created server-side in USD; public origins stay blocked by the
    # payments gate until live keys + merchant international activation
    "International Delegate": [
        {"id": "with_accommodation", "label": "With Accommodation", "amount": 20000, "currency": USD, "enabled": True},
        {"id": "without_accommodation", "label": "Without Accommodation", "amount": 15000, "currency": USD, "enabled": True},
    ],
    "Industry Partner": [
        {"id": "with_accommodation", "label": "With Accommodation", "amount": None, "currency": None, "enabled": False,
         "reason": "Online payment is not available for this selection yet."},
        {"id": "without_accommodation", "label": "Without Accommodation", "amount": None, "currency": None, "enabled": False,
         "reason": "Online payment is not available for this selection yet."},
    ],
    # New categories (2026-12): same confirmed pricing as CVT/Spouse -
    # With ₹8,000 + 18% GST = ₹9,440 · Without ₹5,000 + 18% GST = ₹5,900
    "Doctor": _standard_pricing(),
    "Nurse": _standard_pricing(),
    "Allied Healthcare Professionals": _standard_pricing(),
    "Others": _standard_pricing(),
}

AREA_OPTIONS = [
    "Coronary Interventions",
    "Cardiac Electrophysiology",
    "Imaging",
    "Structural Heart Interventions",
    "Peripheral and Neurovascular Interventions",
    "Calcium Modifications",
    "Others",
]

INDEXES: dict[str, list[IndexModel]] = {
    "registrations": [
        IndexModel([("email", ASCENDING)], name="email"),
        IndexModel([("pass_id", ASCENDING)], name="pass_id"),
    ],
    "presentations": [
        IndexModel([("email", ASCENDING)], name="email_unique", unique=True),
        IndexModel([("created_at", ASCENDING)], name="created_at"),
    ],
    "presentation_uploads": [
        IndexModel([("upload_id", ASCENDING)], name="upload_id", unique=True),
        IndexModel([("created_at", ASCENDING)], name="created_at"),
    ],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:
                logging.getLogger(__name__).error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_pass_id() -> str:
    return "SICT27-" + "".join(random.choices(PASS_ALPHABET, k=6))


def razorpay_keys():
    return os.environ.get('RAZORPAY_KEY_ID'), os.environ.get('RAZORPAY_KEY_SECRET')


def payment_mode() -> str:
    key_id, key_secret = razorpay_keys()
    return 'razorpay' if key_id and key_secret else 'test'


def razorpay_client():
    key_id, key_secret = razorpay_keys()
    if not (key_id and key_secret):
        return None
    import razorpay
    return razorpay.Client(auth=(key_id, key_secret))


def options_for(category: str) -> list | None:
    return FEE_RULES.get(category)


def price_for(rule: dict) -> dict:
    amount, currency = rule["amount"], rule["currency"]
    tax = round(amount * GST_RATE / 100)
    if currency == USD:
        return {"base": amount, "tax_label": "IGST", "tax_rate": GST_RATE, "tax_amount": tax,
                "total": amount + tax, "currency": USD, "accommodation_label": rule["label"]}
    return {"base": amount, "tax_label": "GST", "tax_rate": GST_RATE, "tax_amount": tax,
            "total": amount + tax, "currency": INR, "accommodation_label": rule["label"]}


def preview_for(options: list, rule: dict) -> dict:
    if rule["amount"] is None:
        return {"accommodation": rule["id"], "label": rule["label"], "total": None,
                "currency": None, "enabled": False, "reason": rule.get("reason")}
    p = price_for(rule)
    return {"accommodation": rule["id"], "label": rule["label"], "total": p["total"],
            "currency": p["currency"], "enabled": rule["enabled"], "reason": rule.get("reason")}


def category_status(category: str) -> dict:
    options = options_for(category)
    if not options:
        return {"checkout_enabled": False, "reason": "Online payment is not available for this selection yet.",
                "requires_accommodation": False, "pricing": []}
    rule = options[0]
    return {
        "checkout_enabled": bool(rule["enabled"]),
        "reason": rule.get("reason"),
        "requires_accommodation": category not in ACCOMMODATION_EXEMPT,
        "pricing": [preview_for(options, o) for o in options],
    }


def rule_for(category: str, accommodation: str | None) -> dict | None:
    options = options_for(category)
    if not options:
        return None
    if accommodation:
        for o in options:
            if o["id"] == accommodation:
                return o
    return options[0]


def pricing_for_reg(reg: "Registration") -> dict:
    rule = rule_for(reg.category, reg.accommodation)
    if rule and rule.get("enabled") and rule.get("amount") is not None:
        return price_for(rule)
    return {"base": 0, "tax_label": "", "tax_rate": GST_RATE, "tax_amount": 0,
            "total": reg.fee_amount or 0, "currency": reg.currency or INR}


_EMAIL_FIELDS = {
    "delegate": {"status": "email_status", "error": "email_error",
                 "sent_at": "email_sent_at", "provider_id": "email_provider_id"},
    "admin": {"status": "admin_email_status", "error": "admin_email_error",
              "sent_at": "admin_email_sent_at", "provider_id": "admin_email_provider_id"},
}

_EMAIL_CLAIM_CUTOFF_MIN = 5


async def _deliver_email(reg: "Registration", kind: str) -> "Registration":
    """Send one of the registration emails exactly once via an atomic claim
    (kind: 'delegate' -> confirmation to the delegate, 'admin' -> notification
    to the organizing committee). A claim older than 5 minutes (crash between
    claim and resolution) is recoverable."""
    f = _EMAIL_FIELDS[kind]
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=_EMAIL_CLAIM_CUTOFF_MIN)).isoformat()
    claim = await db.registrations.find_one_and_update(
        {"id": reg.id, "$or": [
            {f["status"]: {"$in": ["pending", "failed"]}},
            {f["status"]: "sending", "updated_at": {"$lt": cutoff}},
        ]},
        {"$set": {f["status"]: "sending", "updated_at": now_iso()}},
    )
    if not claim:
        return await get_reg(reg.id)  # already sent / being sent by another task - no duplicates
    if claim.get(f["status"]) == "sending":
        logger.warning("Reclaiming a stale 'sending' email claim for %s (%s) - a previous send crashed mid-flight; inspect logs around the original attempt", reg.pass_id, kind)
    if kind == "delegate":
        to, subject, html = reg.email, emailer.EMAIL_SUBJECT, emailer.registration_email_html(reg, pricing_for_reg(reg))
    else:
        to, subject, html = emailer.ADMIN_EMAIL, emailer.admin_email_subject(reg), emailer.admin_email_html(reg, pricing_for_reg(reg))
    update = {f["status"]: "sent", f["error"]: None, f["sent_at"]: now_iso()}
    try:
        update[f["provider_id"]] = await emailer.send_email(to=to, subject=subject, html=html, kind=kind)
    except Exception as exc:
        if kind == "admin":
            # the managed proxy's deliverability shield can block the admin
            # inbox (e.g. scitsummit@gmail.com is flagged as a probable typo);
            # fall back to the organizer's own Resend account (owner inbox) so
            # notifications never stop - a verified sictians.com sender makes
            # the primary path deliver directly.
            logger.warning("Admin notification via managed path failed (%s) - falling back to the organizer's own Resend account.", str(exc)[:160])
            try:
                update[f["provider_id"]] = await emailer.send_email(to=to, subject=subject, html=html, kind="admin_owner")
            except Exception as exc2:
                logger.error("Admin email fallback also failed for %s (to %s): %s", reg.pass_id, to, exc2)
                update = {f["status"]: "failed", f["error"]: str(exc2)[:400]}
        else:
            logger.error("%s email failed for %s (to %s): %s", kind.title(), reg.pass_id, to, exc)
            update = {f["status"]: "failed", f["error"]: str(exc)[:400]}
    await db.registrations.update_one({"id": reg.id}, {"$set": {**update, "updated_at": now_iso()}})
    return await get_reg(reg.id)


async def write_confirmation(reg_id: str, update: dict) -> None:
    """Apply the confirmation update with unique-index-safe ID issuance: on the
    rare pass_id collision, mint a fresh Event Registration ID and retry - the
    payment is already captured, so this write must never fail."""
    for attempt in range(3):
        try:
            await db.registrations.update_one({"id": reg_id}, {"$set": update})
            return
        except DuplicateKeyError:
            if attempt == 2:
                raise
            logger.warning("pass_id collision while confirming %s - minting a fresh ID (attempt %d)", reg_id, attempt + 1)
            update = {**update, "pass_id": make_pass_id()}


async def post_registration_tasks(reg_id: str, send_emails: bool = False) -> None:
    """Background: mirror the record to Supabase; after successful payment also
    deliver the delegate confirmation and the admin notification (each exactly
    once, never while payment is pending or failed)."""
    try:
        reg = await get_reg(reg_id)
        if send_emails and reg.status == "confirmed":
            reg = await _deliver_email(reg, "delegate")
            reg = await _deliver_email(reg, "admin")
        synced = await upsert_registration(reg, pricing_for_reg(reg))
        if not synced:
            logger.warning("Supabase mirror skipped for %s (unavailable?)", reg.pass_id)
    except Exception:
        logger.exception("Background registration tasks failed for %s", reg_id)


async def confirm_paid_registration(reg_id: str, tasks: BackgroundTasks, payment_id: str,
                                    payment_method: str | None = None) -> dict:
    """THE single confirmation core shared by the checkout callback (/verify),
    the Razorpay webhook and the reconciliation pass. Idempotent: a confirmed
    registration keeps its original Event Registration ID, its payment
    reference is never overwritten and its emails are never re-queued."""
    reg = await get_reg(reg_id)
    if reg.status == "confirmed":
        return {"confirmed": False, "already_confirmed": True,
                "pass_id": reg.pass_id, "registration": reg}
    update = {"status": "confirmed", "payment_id": payment_id,
              "payment_mode": "razorpay", "pass_id": reg.pass_id or make_pass_id(),
              "last_error": None, "updated_at": now_iso()}
    if payment_method:
        update["payment_method"] = payment_method
    await write_confirmation(reg_id, update)
    confirmed = await get_reg(reg_id)
    tasks.add_task(post_registration_tasks, reg_id, True)
    return {"confirmed": True, "already_confirmed": False,
            "pass_id": confirmed.pass_id, "registration": confirmed}


app = FastAPI()
api_router = APIRouter(prefix="/api")


class Registration(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    pass_id: str | None = Field(default=None)  # the public Event Registration ID - issued only on confirmed payment
    full_name: str = ""
    hospital: str = ""
    designation: str = ""
    category: str = ""
    years_experience: int = 0
    area_of_interest: list[str] = Field(default_factory=list)
    area_other: str = ""
    presentation_interest: str = ""
    accommodation: str | None = None
    city: str = ""
    state: str = ""
    country: str = ""
    email: str
    mobile: str
    status: str = "pending_payment"
    currency: str = INR
    fee_amount: int = 0
    payment_mode: str | None = None
    payment_method: str | None = None
    razorpay_order_id: str | None = None
    payment_id: str | None = None
    last_error: str | None = None
    already_confirmed: bool = False
    different_selection: bool = False
    email_status: str = "pending"
    email_error: str | None = None
    email_sent_at: str | None = None
    email_provider_id: str | None = None
    admin_email_status: str = "pending"
    admin_email_error: str | None = None
    admin_email_sent_at: str | None = None
    admin_email_provider_id: str | None = None
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)

    @field_validator('area_of_interest', mode='before')
    @classmethod
    def coerce_interests(cls, v):
        """Legacy records hold a single interest string - coerce to a list."""
        if v is None:
            return []
        if isinstance(v, str):
            return [v.strip()] if v.strip() else []
        if isinstance(v, (list, tuple)):
            return [str(x).strip() for x in v if str(x).strip()]
        return []


class RegistrationCreate(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    hospital: str = Field(min_length=2, max_length=160)
    designation: str = Field(min_length=2, max_length=120)
    category: str
    years_experience: int = Field(ge=0, le=70)
    area_of_interest: list[str]
    area_other: str = Field("", max_length=255)
    presentation_interest: str
    accommodation: str | None = None
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    country: str = Field(min_length=2, max_length=100)
    email: EmailStr
    mobile: str

    @field_validator('category')
    @classmethod
    def valid_category(cls, v: str) -> str:
        if v not in FEE_RULES:
            raise ValueError('Select a valid category')
        return v

    @field_validator('area_of_interest')
    @classmethod
    def valid_area(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError('Select at least one area of interest')
        for a in v:
            if a not in AREA_OPTIONS:
                raise ValueError('Select a valid area of interest')
        return v

    @field_validator('area_other')
    @classmethod
    def area_other_needed(cls, v: str, info: ValidationInfo) -> str:
        v = (v or '').strip()
        if 'Others' in (info.data.get('area_of_interest') or []) and not v:
            raise ValueError('Please specify your area of specialization')
        return v

    @field_validator('presentation_interest')
    @classmethod
    def valid_presentation_interest(cls, v: str) -> str:
        if v not in ('Willing to Present', 'Need more details', 'Not at present'):
            raise ValueError('Select whether you would like to present a case')
        return v

    @field_validator('accommodation')
    @classmethod
    def valid_accommodation(cls, v: str | None, info: ValidationInfo) -> str | None:
        if v is None:
            return None
        options = options_for(info.data.get('category') or '')
        if not options or v not in [o["id"] for o in options]:
            return None
        return v

    @field_validator('mobile')
    @classmethod
    def clean_mobile(cls, v: str) -> str:
        compact = re.sub(r'[\s\-().]', '', v or '')
        if not re.fullmatch(r'\+?\d{8,15}', compact):
            raise ValueError('Enter a valid phone number (8-15 digits, may start with +)')
        return compact


class VerifyBody(BaseModel):
    razorpay_order_id: str = Field(min_length=1)
    razorpay_payment_id: str = Field(min_length=1)
    razorpay_signature: str = Field(min_length=1)


class TestPayBody(BaseModel):
    outcome: str = Field(pattern='^(success|failure)$')
    method: str | None = Field(default=None, max_length=40)


def reg_from_doc(doc: dict) -> Registration:
    doc = dict(doc)
    doc.pop('_id', None)
    return Registration(**doc)


async def get_reg(reg_id: str) -> Registration:
    doc = await db.registrations.find_one({"id": reg_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Registration not found")
    return reg_from_doc(doc)


@api_router.get("/")
async def root():
    return {"message": "SICT National Summit 2027 registration API"}


PUBLIC_BLOCK_NOTICE = "Online payments will open soon."
# Origins (production site) where payment-order creation stays blocked until
# live checkout is enabled - set PUBLIC_PAYMENTS_BLOCKED_ORIGINS on the backend.
PUBLIC_PAYMENT_BLOCKED_ORIGINS = {
    o.strip().rstrip('/') for o in os.environ.get('PUBLIC_PAYMENTS_BLOCKED_ORIGINS', '').split(',') if o.strip()
}


def public_payments_blocked(request: Request) -> bool:
    origin = (request.headers.get('origin') or '').rstrip('/')
    return origin in PUBLIC_PAYMENT_BLOCKED_ORIGINS


@api_router.get("/event")
async def event_config(request: Request):
    categories = []
    for name in FEE_RULES:
        status = category_status(name)
        categories.append({
            "name": name,
            "requires_accommodation": status["requires_accommodation"],
            "checkout_enabled": status["checkout_enabled"],
            "reason": status["reason"],
            "pricing": status["pricing"],
        })
    return {
        "name": "SICT National Summit 2027",
        "organizer": "Society of Invasive Cardiovascular Technologists (SICT)",
        "location": "Andhra Pradesh, India",
        "dates": "Jan 29 - 31, 2027",
        "venue": "Fortune Murali Park, Vijayawada",
        "currency": INR,
        "payment_mode": payment_mode(),
        "payments_public_blocked": public_payments_blocked(request),
        "categories": categories,
        "area_options": AREA_OPTIONS,
    }


@api_router.post("/registrations", response_model=Registration)
async def create_registration(payload: RegistrationCreate, tasks: BackgroundTasks):
    email = payload.email.lower().strip()
    mobile = payload.mobile

    confirmed = await db.registrations.find_one({"email": email, "status": "confirmed"}, {"_id": 0})
    if confirmed:
        reg = reg_from_doc(confirmed)
        detail_updates = {}
        # complete details missing on records created before the full form existed (never overwrite existing values)
        for field in ("full_name", "hospital", "designation", "area_other", "presentation_interest", "city", "state", "country", "mobile"):
            new_val = getattr(payload, field)
            old_val = getattr(reg, field, "") or ""
            if new_val and str(new_val).strip() and not str(old_val).strip():
                detail_updates[field] = str(new_val).strip()
        # multi-select interests: fill only records that have none (earlier selections preserved)
        if payload.area_of_interest and not reg.area_of_interest:
            detail_updates["area_of_interest"] = payload.area_of_interest
        if payload.years_experience and not reg.years_experience:
            detail_updates["years_experience"] = payload.years_experience

        # records created under retired category names are renewed to the submitted category
        if reg.category not in FEE_RULES:
            detail_updates["category"] = payload.category
        new_category = detail_updates.get("category", reg.category)
        options = options_for(new_category or "") or []
        valid_ids = [o["id"] for o in options]

        # keep the option the delegate actually paid for; adopt a selection only when the record has none
        if new_category in ACCOMMODATION_EXEMPT or not options:
            acc_effective = None
        elif reg.accommodation in valid_ids:
            acc_effective = reg.accommodation
        elif payload.accommodation in valid_ids:
            acc_effective = payload.accommodation
        else:
            acc_effective = None
        if acc_effective != reg.accommodation:
            detail_updates["accommodation"] = acc_effective

        if not reg.fee_amount and new_category:
            rule = rule_for(new_category, acc_effective)
            if rule and rule["enabled"] and rule["amount"] is not None:
                price = price_for(rule)
                detail_updates["fee_amount"] = price["total"]
                detail_updates["currency"] = price["currency"]

        if not reg.payment_method and reg.payment_id and str(reg.payment_id).startswith("test_pay"):
            detail_updates["payment_method"] = "Test Payment"

        if detail_updates:
            detail_updates["updated_at"] = now_iso()
            await db.registrations.update_one({"id": reg.id}, {"$set": detail_updates})
            reg = reg_from_doc({**confirmed, **detail_updates})

        reg.already_confirmed = True
        # a different category/accommodation on an already-paid email is a new registration attempt,
        # not an update - flag it so the UI shows a clear notice instead of the existing confirmation
        sel_options = options_for(payload.category) or []
        sel_acc = payload.accommodation if payload.accommodation in [o["id"] for o in sel_options] else None
        reg.different_selection = payload.category != reg.category or sel_acc != reg.accommodation
        tasks.add_task(post_registration_tasks, reg.id, False)
        return reg

    updates = payload.model_dump(exclude={"email"})
    updates = {k: (v.strip() if isinstance(v, str) else v) for k, v in updates.items()}
    updates["email"] = email
    updates["updated_at"] = now_iso()
    if updates.get("category") in ACCOMMODATION_EXEMPT:
        updates["accommodation"] = None

    existing = await db.registrations.find_one(
        {"email": email, "status": {"$in": ["pending_payment", "payment_failed"]}}, {"_id": 0}
    )
    if existing:
        await db.registrations.update_one({"id": existing["id"]}, {"$set": updates})
        existing.update(updates)
        tasks.add_task(post_registration_tasks, existing["id"], False)
        return reg_from_doc(existing)

    reg = Registration(**updates)
    await db.registrations.insert_one(reg.model_dump())
    tasks.add_task(post_registration_tasks, reg.id, False)
    return reg


@api_router.get("/registrations/{reg_id}", response_model=Registration)
async def read_registration(reg_id: str):
    return await get_reg(reg_id)


@api_router.post("/registrations/{reg_id}/checkout")
async def create_checkout(reg_id: str, tasks: BackgroundTasks, request: Request):
    reg = await get_reg(reg_id)
    tasks.add_task(post_registration_tasks, reg_id, False)
    if reg.status == "confirmed":
        return {"mode": "already", "reg": reg}

    # public site: order creation stays blocked until live checkout is enabled
    if public_payments_blocked(request):
        return {"mode": "disabled", "reason": PUBLIC_BLOCK_NOTICE, "reg": reg}

    rule = rule_for(reg.category, reg.accommodation) or options_for(reg.category or '')
    if not rule:
        return {"mode": "disabled", "reason": "Online payment is not available for this selection yet.", "reg": reg}
    if isinstance(rule, list):
        rule = rule[0]
    if not rule["enabled"]:
        return {"mode": "disabled", "reason": rule.get("reason") or "Online payment is not available for this selection yet.", "reg": reg}

    breakdown = price_for(rule)

    if payment_mode() == 'razorpay':
        rc = razorpay_client()
        try:
            order = rc.order.create({
                "amount": breakdown["total"],
                "currency": breakdown["currency"],
                "receipt": reg.pass_id or reg.id,
                "payment_capture": 1,
            })
        except Exception as exc:
            logger.warning("Razorpay order creation failed for %s (%s): %s", reg.pass_id, breakdown["currency"], exc)
            return {
                "mode": "disabled", "reg": reg,
                "reason": ("USD checkout is temporarily unavailable - international payments are not yet "
                           "enabled on the merchant account. Your selection stays in USD."
                           if breakdown["currency"] == USD else
                           "The payment gateway is temporarily unavailable. Please try again in a moment."),
            }
        await db.registrations.update_one(
            {"id": reg.id},
            {"$set": {"razorpay_order_id": order["id"], "payment_mode": "razorpay",
                      "fee_amount": breakdown["total"], "currency": breakdown["currency"],
                      "status": "pending_payment", "last_error": None, "updated_at": now_iso()}},
        )
        key_id, _ = razorpay_keys()
        return {
            "mode": "razorpay", "key_id": key_id, "order_id": order["id"],
            "amount": breakdown["total"], "currency": breakdown["currency"], "breakdown": breakdown,
            "name": reg.full_name, "email": reg.email, "contact": reg.mobile,
        }

    await db.registrations.update_one(
        {"id": reg.id},
        {"$set": {"payment_mode": "test", "fee_amount": breakdown["total"], "currency": breakdown["currency"],
                  "status": "pending_payment", "last_error": None, "updated_at": now_iso()}},
    )
    return {
        "mode": "test", "amount": breakdown["total"], "currency": breakdown["currency"], "breakdown": breakdown,
        "name": reg.full_name, "email": reg.email, "contact": reg.mobile,
    }


@api_router.post("/registrations/{reg_id}/verify", response_model=Registration)
async def verify_payment(reg_id: str, body: VerifyBody, tasks: BackgroundTasks, request: Request):
    # public site: payment verification stays blocked until live checkout is enabled
    if public_payments_blocked(request):
        raise HTTPException(status_code=403, detail=PUBLIC_BLOCK_NOTICE)
    reg = await get_reg(reg_id)
    tasks.add_task(post_registration_tasks, reg_id, True)
    if reg.status == "confirmed":
        return reg

    key_id, key_secret = razorpay_keys()
    if not (key_id and key_secret):
        raise HTTPException(status_code=400, detail="Razorpay is not configured")

    if reg.razorpay_order_id and body.razorpay_order_id != reg.razorpay_order_id:
        raise HTTPException(status_code=400, detail="Order does not match this registration")

    rc = razorpay_client()
    try:
        order = None
        # transient gateway hiccups (rate limits, momentary 5xx) must not fail a
        # legitimate payment - retry the fetch with a short backoff first
        for attempt in range(3):
            try:
                order = rc.order.fetch(body.razorpay_order_id)
                break
            except HTTPException:
                raise
            except Exception:
                if attempt == 2:
                    raise
                await asyncio.sleep(0.8 * (attempt + 1))
        if order.get("amount") != reg.fee_amount or order.get("currency") != reg.currency:
            raise HTTPException(status_code=400, detail="Payment amount verification failed. Please contact the organizing committee.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=400, detail="We couldn't verify the payment with the gateway. Please retry in a moment.")

    expected = hmac.new(
        key_secret.encode(),
        f"{body.razorpay_order_id}|{body.razorpay_payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, body.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature verification failed")

    update = {"payment_id": body.razorpay_payment_id}
    payment_state = None
    with suppress(Exception):
        # fetch the payment to confirm capture + order ownership; unresolvable
        # ids (test-mode simulations) leave payment_state None - the signature +
        # order amount/currency checks above remain the gate
        payment_state = rc.payment.fetch(body.razorpay_payment_id)
    if payment_state is not None:
        if payment_state.get("order_id") != body.razorpay_order_id:
            raise HTTPException(status_code=400, detail="Payment does not belong to this order. Please contact the organizing committee.")
        if payment_state.get("status") != "captured":
            raise HTTPException(status_code=409, detail="We're verifying your payment. Please check back in a moment.")
        update["payment_method"] = {"upi": "UPI", "card": "Card", "netbanking": "Net Banking",
                                    "wallet": "Wallet", "emi": "EMI"}.get((payment_state.get("method") or "").lower())
    # the same confirmation core as the Razorpay webhook: one SICT27 ID,
    # exactly once, then the delegate + admin emails
    result = await confirm_paid_registration(reg.id, tasks, update["payment_id"], update.get("payment_method"))
    return result["registration"]


@api_router.post("/registrations/{reg_id}/test-pay", response_model=Registration)
async def test_pay(reg_id: str, body: TestPayBody, tasks: BackgroundTasks, request: Request):
    # public site: payment simulation stays blocked until live checkout is enabled
    if public_payments_blocked(request):
        raise HTTPException(status_code=403, detail=PUBLIC_BLOCK_NOTICE)
    if payment_mode() != 'test':
        raise HTTPException(status_code=400, detail="Test payments are disabled once Razorpay keys are configured")
    reg = await get_reg(reg_id)
    tasks.add_task(post_registration_tasks, reg_id, True)
    if reg.status == "confirmed":
        return reg

    rule = rule_for(reg.category, reg.accommodation)
    if not rule or not rule["enabled"]:
        raise HTTPException(status_code=400, detail="Online payment is not available for this selection yet.")

    if body.outcome == "success":
        method_labels = {"upi": "UPI", "card_debit": "Debit Card", "card_credit": "Credit Card",
                         "netbanking": "Net Banking", "other": "Other Methods"}
        method = method_labels.get((body.method or "").lower(), (body.method or "Test Payment")[:40])
        update = {"status": "confirmed", "payment_id": f"test_pay_{uuid.uuid4().hex[:12]}",
                  "payment_mode": "test", "payment_method": method,
                  "pass_id": reg.pass_id or make_pass_id(),
                  "last_error": None, "updated_at": now_iso()}
    else:
        update = {"status": "payment_failed", "last_error": "Payment was declined (simulated)",
                  "updated_at": now_iso()}
    await write_confirmation(reg.id, update)
    return await get_reg(reg_id)


@api_router.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request, tasks: BackgroundTasks):
    """Server-to-server payment confirmation (Razorpay webhook) - the safety
    net for delegates whose browser never returns to the site after a
    successful payment. On payment.captured the SAME confirmation core used by
    /verify issues the SICT27 ID exactly once and queues the confirmation
    emails. The X-Razorpay-Signature header (HMAC-SHA256 of the raw body with
    RAZORPAY_WEBHOOK_SECRET) is verified before anything else; an unconfigured
    secret rejects with 503 so Razorpay retries once it is set. Delayed or
    repeated deliveries are naturally idempotent."""
    raw = await request.body()
    secret = (os.environ.get("RAZORPAY_WEBHOOK_SECRET") or "").strip()
    if not secret:
        logger.error("Razorpay webhook rejected: RAZORPAY_WEBHOOK_SECRET is not configured")
        raise HTTPException(status_code=503, detail="Webhook secret not configured")
    signature = request.headers.get("x-razorpay-signature") or ""
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        logger.warning("Razorpay webhook rejected: invalid signature")
        raise HTTPException(status_code=400, detail="Invalid webhook signature")
    try:
        event = json.loads(raw or b"{}")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid webhook payload")
    event_type = event.get("event") or ""
    if event_type != "payment.captured":
        return {"status": "ignored", "event": event_type}
    payment = ((event.get("payload") or {}).get("payment") or {}).get("entity") or {}
    order_id = payment.get("order_id")
    payment_id = payment.get("id")
    if not order_id or not payment_id:
        return {"status": "ignored", "event": event_type, "reason": "missing order/payment id"}
    doc = await db.registrations.find_one({"razorpay_order_id": order_id})
    if not doc:
        logger.warning("Razorpay webhook %s for unknown order %s - acknowledged", event_type, order_id)
        return {"status": "ignored", "reason": "unknown order"}
    reg = reg_from_doc(doc)
    if reg.status == "confirmed":
        return {"status": "already_confirmed", "registration_id": reg.pass_id}
    # cross-check the captured amount/currency against the stored order
    if payment.get("amount") != reg.fee_amount or (payment.get("currency") or reg.currency) != reg.currency:
        logger.error("Razorpay webhook amount/currency mismatch for %s (order %s): gateway %s %s vs stored %s %s",
                     reg.id, order_id, payment.get("amount"), payment.get("currency"), reg.fee_amount, reg.currency)
        return {"status": "ignored", "reason": "amount mismatch"}
    method_label = {"upi": "UPI", "card": "Card", "netbanking": "Net Banking",
                    "wallet": "Wallet", "emi": "EMI"}.get((payment.get("method") or "").lower())
    result = await confirm_paid_registration(reg.id, tasks, payment_id, method_label)
    logger.info("Razorpay webhook confirmed %s (%s) via payment %s", result["pass_id"], reg.email, payment_id)
    return {"status": "confirmed" if result["confirmed"] else "already_confirmed",
            "registration_id": result["pass_id"]}


@api_router.post("/admin/reconcile-payments")
async def reconcile_payments(request: Request, tasks: BackgroundTasks, dry_run: bool = False):
    """Repair pass for paid-but-unconfirmed registrations (e.g. payments that
    completed while the delegate's browser never reached /verify and no
    webhook was yet configured). Every pending registration with a Razorpay
    order is re-verified DIRECTLY with Razorpay (order payments; a captured
    payment whose amount AND currency match the stored fee). A captured
    payment marks the ORIGINAL record confirmed, issues its SICT27 ID exactly
    once (existing IDs are always preserved) and queues the confirmation
    emails - no delegate is ever asked to pay again. Requires ADMIN_TOKEN via
    X-Admin-Token; ?dry_run=true lists what would be repaired."""
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    supplied = (request.headers.get("x-admin-token") or "").strip()
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Admin token required")
    if payment_mode() != "razorpay":
        return {"error": "Razorpay is not configured on this backend", "checked": 0, "repaired": 0, "results": []}
    rc = razorpay_client()
    results, checked, repaired = [], 0, 0
    query = {"status": {"$ne": "confirmed"}, "razorpay_order_id": {"$nin": [None, ""]}}
    async for doc in db.registrations.find(query, {"_id": 0}):
        checked += 1
        reg = reg_from_doc(doc)
        entry = {"id": reg.id, "registration_id": reg.pass_id, "email": reg.email,
                 "order_id": reg.razorpay_order_id, "record_status": reg.status}
        payments = None
        with suppress(Exception):
            payments = rc.order.payments(reg.razorpay_order_id)
        if isinstance(payments, dict):
            payments = payments.get("items") or []
        captured = [p for p in (payments or [])
                    if (p.get("status") or "").lower() == "captured"
                    and p.get("order_id") == reg.razorpay_order_id]
        if not captured:
            entry["result"] = "still_pending"
            results.append(entry)
            continue
        payment = next((p for p in captured if p.get("id") == doc.get("payment_id")), captured[0])
        if payment.get("amount") != reg.fee_amount or (payment.get("currency") or reg.currency) != reg.currency:
            entry["result"] = "amount_mismatch"
            entry["detail"] = (f"gateway {payment.get('amount')} {payment.get('currency')} "
                               f"vs stored {reg.fee_amount} {reg.currency}")
            results.append(entry)
            continue
        if dry_run:
            entry["result"] = "would_confirm"
            entry["gateway_payment_id"] = payment.get("id")
            results.append(entry)
            continue
        method_label = {"upi": "UPI", "card": "Card", "netbanking": "Net Banking",
                        "wallet": "Wallet", "emi": "EMI"}.get((payment.get("method") or "").lower())
        result = await confirm_paid_registration(reg.id, tasks, payment.get("id"), method_label)
        repaired += 1
        entry.update({"result": "confirmed", "registration_id": result["pass_id"],
                      "gateway_payment_id": payment.get("id")})
        refreshed = await get_reg(reg.id)
        with suppress(Exception):
            await upsert_registration(refreshed, pricing_for_reg(refreshed))
        results.append(entry)
    return {"checked": checked, "repaired": repaired, "results": results}
@api_router.post("/admin/retry-emails")
async def retry_emails(request: Request, dry_run: bool = False):
    """Re-deliver the delegate confirmation and/or the admin notification for
    CONFIRMED registrations whose email status is pending or failed. Unpaid
    registrations are skipped (their emails are not due until payment is
    confirmed) and delivered emails are never resent, so no duplicates can be
    produced. Requires the ADMIN_TOKEN environment variable and a matching
    X-Admin-Token header; pass ?dry_run=true to list what would be retried."""
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    supplied = (request.headers.get("x-admin-token") or "").strip()
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Admin token required")
    results, processed = [], 0
    async for doc in db.registrations.find({"status": "confirmed", "$or": [
            {"email_status": {"$in": ["pending", "failed"]}},
            {"admin_email_status": {"$in": ["pending", "failed"]}}]},
            {"_id": 0}):
        reg = Registration(**doc)
        entry = {"id": reg.id, "registration_id": reg.pass_id, "email": reg.email}
        would = {"delegate": reg.email_status != "sent", "admin": reg.admin_email_status != "sent"}
        if dry_run:
            entry.update({"would_retry": would})
            results.append(entry)
            continue
        try:
            if would["delegate"]:
                reg = await _deliver_email(reg, "delegate")
                entry["delegate_status"] = reg.email_status
            if would["admin"]:
                reg = await _deliver_email(reg, "admin")
                entry["admin_status"] = reg.admin_email_status
            await upsert_registration(reg, pricing_for_reg(reg))
            entry["mirrored_to_supabase"] = True
        except Exception as exc:
            logger.error("Retry failed for %s: %s", reg.id, exc)
            entry["error"] = str(exc)[:300]
        results.append(entry)
        processed += 1
    # re-mirror presentation submissions whose Supabase write is pending/failed
    from database import upsert_presentation
    presentations_remirrored = 0
    async for doc in db.presentations.find({"$or": [
            {"mirror_status": {"$in": ["pending", "failed"]}},
            {"mirror_status": None}]}, {"_id": 0}):
        try:
            if await upsert_presentation(doc):
                await db.presentations.update_one({"id": doc["id"]}, {"$set": {"mirror_status": "synced"}})
                presentations_remirrored += 1
        except Exception as exc:
            logger.error("Presentation mirror retry failed for %s: %s", doc.get("id"), exc)
    # re-upload presentation files whose Supabase Storage copy is pending/failed
    presentations_restored = 0
    async for doc in db.presentations.find({"$or": [
            {"storage_status": {"$in": ["pending", "failed"]}},
            {"storage_status": None}]}, {"_id": 0}):
        try:
            await sync_presentation_storage_with_retry(doc["id"])
            refreshed = await db.presentations.find_one({"id": doc["id"]}, {"storage_status": 1})
            if refreshed and refreshed.get("storage_status") == "synced":
                presentations_restored += 1
        except Exception as exc:
            logger.error("Presentation storage retry failed for %s: %s", doc.get("id"), exc)
    return {"dry_run": dry_run, "processed": processed, "presentations_remirrored": presentations_remirrored, "presentations_storage_resynced": presentations_restored, "results": results}


_PRESENTATION_EMAILS = {
    "delegate": {"status": "email_status", "error": "email_error",
                 "provider_id": "email_provider_id", "sent_at": "email_sent_at"},
    "host": {"status": "admin_email_status", "error": "admin_email_error",
             "provider_id": "admin_email_provider_id", "sent_at": "admin_email_sent_at"},
}


async def _deliver_presentation_email(doc: dict, kind: str) -> str:
    """Re-deliver ONE presentation email (kind: 'delegate' or 'host') exactly
    once via an atomic status claim. Only pending/failed emails are claimed -
    anything already accepted by the provider can never be resent."""
    f = _PRESENTATION_EMAILS[kind]
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=_EMAIL_CLAIM_CUTOFF_MIN)).isoformat()
    claimed = await db.presentations.find_one_and_update(
        {"id": doc["id"], "$or": [
            {f["status"]: {"$in": ["pending", "failed"]}},
            {f["status"]: "sending", "$or": [
                {f["sent_at"]: None}, {f["sent_at"]: {"$lt": cutoff}}]}]},
        {"$set": {f["status"]: "sending"}}, {"_id": 0})
    if not claimed:
        return doc.get(f["status"]) or "sent"
    sub = dict(claimed)
    if kind == "delegate":
        to, send_kind, reply_to = sub["email"], "delegate", emailer.ADMIN_EMAIL
        subject = emailer.presentation_delegate_subject(sub)
        html = emailer.presentation_delegate_html(sub)
    else:
        to, send_kind, reply_to = emailer.ADMIN_EMAIL, "admin", None
        subject = emailer.presentation_host_subject(sub)
        html = emailer.presentation_host_html(sub)
    update = {f["status"]: "sent", f["error"]: None, f["sent_at"]: now_iso()}
    try:
        update[f["provider_id"]] = await emailer.send_email(
            to=to, subject=subject, html=html, kind=send_kind, reply_to=reply_to)
    except Exception as exc:
        logger.error("Presentation %s email retry failed for %s: %s", kind, doc.get("id"), exc)
        update = {f["status"]: "failed", f["error"]: str(exc)[:400], f["sent_at"]: now_iso()}
    await db.presentations.update_one({"id": doc["id"]}, {"$set": update})
    return update[f["status"]]


@api_router.post("/admin/retry-presentation-emails")
async def retry_presentation_emails(request: Request, dry_run: bool = False):
    """Targeted re-delivery of the presentation submission emails: the
    delegate confirmation and the host notification to sictsummit@gmail.com
    are retried INDEPENDENTLY for submissions where that email is pending or
    failed; anything already accepted by the provider (sent) is skipped, so
    retries can never duplicate an email. Requires ADMIN_TOKEN via
    X-Admin-Token; ?dry_run=true lists what would be retried."""
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    supplied = (request.headers.get("x-admin-token") or "").strip()
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Admin token required")
    from database import upsert_presentation
    results, processed = [], 0
    async for doc in db.presentations.find({"$or": [
            {"email_status": {"$in": ["pending", "failed"]}},
            {"admin_email_status": {"$in": ["pending", "failed"]}}]}, {"_id": 0}):
        entry = {"id": doc.get("id"), "email": doc.get("email"),
                 "presentation_title": (doc.get("presentation_title") or "")[:80]}
        would = {"delegate": doc.get("email_status") != "sent",
                 "host": doc.get("admin_email_status") != "sent"}
        if dry_run:
            entry["would_retry"] = would
            results.append(entry)
            continue
        for kind, due in would.items():
            if due:
                entry[f"{kind}_status"] = await _deliver_presentation_email(doc, kind)
        processed += 1
        with suppress(Exception):
            fresh = await db.presentations.find_one({"id": doc["id"]}, {"_id": 0})
            if fresh:
                await upsert_presentation(fresh)
        results.append(entry)
    return {"dry_run": dry_run, "processed": processed, "results": results}


# ---------- Scientific presentation submissions ----------

PRESENTATION_MAX_BYTES = 100 * 1024 * 1024  # 100 MB
PRESENTATION_CHUNK_MAX = 8 * 1024 * 1024  # per-request chunk guard
PRESENTATION_MAGIC = {  # (extension, content-type, leading magic bytes)
    "pdf": b"%PDF-",
    "pptx": b"PK\x03\x04",
    "ppt": b"\xd0\xcf\x11\xe0",
}

PRESENTATION_DUPLICATE_MESSAGE = (
    "A presentation has already been submitted using this email address. "
    "Please contact the Scientific Committee if you need to make a change."
)

# required salutation choices, shown in this exact order on the form
SALUTATIONS = ("Mr.", "Ms.", "Mrs.", "Dr.", "Prof.")


class PresentationFile(BaseModel):
    file_name: str = Field(min_length=3, max_length=200)
    content_type: str = Field(max_length=100)
    size: int = Field(gt=0, le=PRESENTATION_MAX_BYTES)
    gridfs_id: str  # GridFS ObjectId as string


class Presentation(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    email: EmailStr
    salutation: str = ""  # legacy submissions (pre-salutation) keep the submitted name as-is
    full_name: str = Field(min_length=3, max_length=120)
    designation: str = Field(min_length=2, max_length=120)
    hospital: str = Field(min_length=2, max_length=160)
    place: str = Field("", max_length=100)
    state: str = Field("", max_length=100)
    mobile: str
    whatsapp: str
    registered: str  # 'yes' | 'not_yet'
    registration_number: str = Field("", max_length=40)
    international: str = "no"  # 'yes' | 'no'
    presentation_title: str = Field(min_length=5, max_length=300)
    remarks: str = Field("", max_length=2000)
    file: PresentationFile | None = None
    storage_path: str = ""  # Supabase Storage object path (private 'presentations' bucket)
    storage_status: str = "pending"  # pending | synced | failed
    mirror_status: str = "pending"  # Supabase mirror: pending | synced | failed
    email_status: str = "pending"  # delegate copy
    email_error: str | None = None
    email_provider_id: str | None = None
    email_sent_at: str | None = None
    admin_email_status: str = "pending"  # host notification
    admin_email_error: str | None = None
    admin_email_provider_id: str | None = None
    admin_email_sent_at: str | None = None
    created_at: str = Field(default_factory=now_iso)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v):
        """One submission per address: trim + lowercase before the unique index sees it."""
        return str(v or "").strip().lower()

    @field_validator("mobile", "whatsapp")
    @classmethod
    def ten_digits(cls, v):
        digits = re.sub(r"\D", "", str(v or ""))
        if not re.fullmatch(r"\d{10}", digits):
            raise ValueError("must be exactly 10 digits")
        return digits

    @field_validator("registered")
    @classmethod
    def registered_choice(cls, v):
        if v not in ("yes", "not_yet"):
            raise ValueError("must be 'yes' or 'not_yet'")
        return v


class PresentationCreate(BaseModel):
    email: EmailStr
    salutation: str = ""
    full_name: str = Field(min_length=3, max_length=120)
    designation: str = Field(min_length=2, max_length=120)
    hospital: str = Field(min_length=2, max_length=160)
    place: str = Field("", max_length=100)
    state: str = Field("", max_length=100)
    mobile: str
    whatsapp: str
    registered: str
    registration_number: str = Field("", max_length=40)
    international: str
    presentation_title: str = Field(min_length=5, max_length=300)
    remarks: str = Field("", max_length=2000)
    upload_id: str = ""  # optional: absent when no presentation file is attached

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v):
        return str(v or "").strip().lower()

    @field_validator("mobile", "whatsapp")
    @classmethod
    def ten_digits(cls, v):
        digits = re.sub(r"\D", "", str(v or ""))
        if not re.fullmatch(r"\d{10}", digits):
            raise ValueError("must be exactly 10 digits")
        return digits

    @field_validator("registered")
    @classmethod
    def registered_choice(cls, v):
        if v not in ("yes", "not_yet"):
            raise ValueError("must be 'yes' or 'not_yet'")
        return v

    @field_validator("international")
    @classmethod
    def international_choice(cls, v):
        if v not in ("yes", "no"):
            raise ValueError("must be 'yes' or 'no'")
        return v

    @field_validator("registration_number")
    @classmethod
    def registration_number_format(cls, v):
        """When registered, exactly the last 6 characters of the ID: letters
        and numbers only, surrounding spaces ignored, letters uppercased."""
        code = str(v or "").strip().upper()
        if not code:
            return v
        if not re.fullmatch(r"[A-Z0-9]{6}", code):
            raise ValueError("Registration number must be exactly 6 letters or numbers.")
        return code

    @model_validator(mode="after")
    def apply_international_and_registration_rules(self):
        # a salutation MUST be chosen explicitly from the list
        if (self.salutation or "").strip() not in SALUTATIONS:
            raise ValueError("Please choose a salutation.")
        self.salutation = self.salutation.strip()
        # international delegates skip State and Place (values cleared);
        # everyone else must provide both
        if self.international == "yes":
            self.place = ""
            self.state = ""
        else:
            if not (self.place or "").strip():
                raise ValueError("Please enter your place.")
            if not (self.state or "").strip():
                raise ValueError("Please select a state.")
        if self.registered == "yes" and not (self.registration_number or "").strip():
            raise ValueError("Please enter your SICT Registration Number.")
        return self


class PresentationUploadInit(BaseModel):
    email: EmailStr
    file_name: str = Field(min_length=3, max_length=200)
    content_type: str = Field(max_length=100)
    size: int = Field(gt=0, le=PRESENTATION_MAX_BYTES)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v):
        return str(v or "").strip().lower()


def _presentation_file_guard(file_name: str, content_type: str, size: int) -> str | None:
    """Return an error message when the upload violates the type/size rules."""
    if size > PRESENTATION_MAX_BYTES:
        return "The presentation file is larger than 100 MB. Please upload a smaller file."
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext not in PRESENTATION_MAGIC:
        return "Only PDF, PPT or PPTX files are accepted."
    allowed_ct = ("application/pdf", "application/vnd.ms-powerpoint",
                  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                  "application/octet-stream")
    if content_type and content_type not in allowed_ct:
        return "Only PDF, PPT or PPTX files are accepted."
    return None


def _magic_ok(file_name: str, head: bytes) -> bool:
    ext = file_name.rsplit(".", 1)[-1].lower()
    magic = PRESENTATION_MAGIC.get(ext)
    return bool(magic) and head.startswith(magic)


async def mirror_presentation_with_retry(sub_id: str) -> None:
    """Mirror the submission to Supabase (upsert by ID - retries can never
    duplicate rows). Retries with backoff so a transient Supabase outage never
    makes the delegate resubmit; the outcome is recorded as mirror_status."""
    from database import upsert_presentation
    delays = (2, 5, 10)
    for attempt in range(len(delays) + 1):
        try:
            doc = await db.presentations.find_one({"id": sub_id}, {"_id": 0})
            if not doc:
                return
            ok = await upsert_presentation(doc)
            if ok:
                await db.presentations.update_one({"id": sub_id}, {"$set": {"mirror_status": "synced"}})
                return
            status = "pending" if attempt < len(delays) else "failed"
            if attempt < len(delays):
                await asyncio.sleep(delays[attempt])
        except Exception as exc:
            logger.error("Presentation mirror attempt %d failed for %s: %s", attempt + 1, sub_id, exc)
            status = "pending" if attempt < len(delays) else "failed"
            if attempt < len(delays):
                await asyncio.sleep(delays[attempt])
        try:
            await db.presentations.update_one({"id": sub_id}, {"$set": {"mirror_status": status}})
        except Exception:
            pass


async def sync_presentation_storage_with_retry(sub_id: str) -> None:
    """Copy the GridFS file into the private Supabase Storage 'presentations'
    bucket so organizers can download it from Supabase - Storage - Files.
    GridFS stays the source of truth; the same object path is used on every
    attempt and uploads are upserts, so retries can never duplicate files.
    The outcome is recorded as storage_status on the submission."""
    delays = (2, 5, 10)
    for attempt in range(len(delays) + 1):
        status = "pending" if attempt < len(delays) else "failed"
        try:
            doc = await db.presentations.find_one({"id": sub_id}, {"_id": 0})
            if not doc:
                return
            if not doc.get("file"):
                # no attachment: nothing to copy - mark the sync terminal
                if doc.get("storage_status") != "synced":
                    await db.presentations.update_one({"id": sub_id}, {"$set": {"storage_status": "synced"}})
                return
            path = doc.get("storage_path") or supabase_storage.object_path(sub_id, doc["file"]["file_name"])
            stream = BytesIO()
            await _presentation_bucket().download_to_stream(ObjectId(doc["file"]["gridfs_id"]), stream)
            ok = await supabase_storage.upload_object(
                path, stream.getvalue(),
                doc["file"].get("content_type") or "application/octet-stream",
            )
            if ok:
                await db.presentations.update_one(
                    {"id": sub_id},
                    {"$set": {"storage_path": path, "storage_status": "synced"}},
                )
                return
            if attempt < len(delays):
                await asyncio.sleep(delays[attempt])
        except Exception as exc:
            logger.error("Storage sync attempt %d failed for %s: %s", attempt + 1, sub_id, exc)
            if attempt < len(delays):
                await asyncio.sleep(delays[attempt])
        try:
            await db.presentations.update_one({"id": sub_id}, {"$set": {"storage_status": status}})
        except Exception:
            pass


@api_router.post("/presentations/upload/init")
async def presentation_upload_init(body: PresentationUploadInit):
    """Start a chunked upload (bypasses proxy body-size limits). The delegate
    may retry a failed upload without losing the form."""
    err = _presentation_file_guard(body.file_name, body.content_type, body.size)
    if err:
        raise HTTPException(status_code=400, detail=err)
    upload_id = uuid.uuid4().hex
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    # soft-expire abandoned upload sessions (records are never hard-deleted);
    # expired sessions are refused at finalize and their chunk buffers GC'd
    await db.presentation_uploads.update_many(
        {"created_at": {"$lt": cutoff}, "expired": {"$ne": True}},
        {"$set": {"expired": True}},
    )
    await db.presentation_chunks.delete_many({
        "_id.upload_id": {"$in": [d["upload_id"] for d in await db.presentation_uploads.find(
            {"expired": True}, {"upload_id": 1}).to_list(200)]},
    })
    await db.presentation_uploads.insert_one({
        "upload_id": upload_id,
        "email": body.email,
        "file_name": body.file_name,
        "content_type": body.content_type,
        "size": body.size,
        "received": 0,
        "created_at": now_iso(),
    })
    return {"upload_id": upload_id, "chunk_size": 5 * 1024 * 1024}


@api_router.put("/presentations/upload/{upload_id}/chunks/{index}")
async def presentation_upload_chunk(upload_id: str, index: int, request: Request):
    if index < 0 or index > 4096:
        raise HTTPException(status_code=400, detail="Invalid chunk index")
    data = await request.body()
    if not data or len(data) > PRESENTATION_CHUNK_MAX:
        raise HTTPException(status_code=400, detail="Invalid chunk size")
    session = await db.presentation_uploads.find_one({"upload_id": upload_id})
    if not session:
        raise HTTPException(status_code=404, detail="Upload session not found - please start the upload again")
    if session.get("expired"):
        raise HTTPException(status_code=410, detail="Upload session expired - please start the upload again")
    total = session["received"] + len(data) if index not in session.get("indexes", []) else session["received"]
    indexes = set(session.get("indexes", []))
    indexes.add(index)
    await db.presentation_chunks.replace_one(
        {"_id": {"upload_id": upload_id, "index": index}},
        {"_id": {"upload_id": upload_id, "index": index}, "data": data},
        upsert=True,
    )
    await db.presentation_uploads.update_one(
        {"upload_id": upload_id},
        {"$set": {"received": len(indexes) * PRESENTATION_CHUNK_MAX if len(indexes) * PRESENTATION_CHUNK_MAX <= session["size"] else session["size"], "indexes": sorted(indexes)}},
    )
    return {"received_chunks": len(indexes)}


async def send_presentation_emails(sub_id: str) -> None:
    """Send the delegate confirmation and the host notification exactly once,
    only after the submission (and any attached file) is saved. Failures keep
    the submission intact and are recorded per email; they are never retried,
    and duplicates/retries of a submission cannot trigger another pair."""
    try:
        doc = await db.presentations.find_one({"id": sub_id}, {"_id": 0})
        if not doc:
            return
        sub = Presentation(**doc)

        async def _one(kind: str, to: str, subject: str, html: str, status_field: str, error_field: str, provider_field: str, sent_field: str, reply_to: str | None = None):
            try:
                provider_id = await emailer.send_email(
                    to=to, subject=subject, html=html, kind=kind, reply_to=reply_to,
                )
                await db.presentations.update_one(
                    {"id": sub_id},
                    {"$set": {status_field: "sent" if provider_id else "failed",
                              provider_field: provider_id,
                              error_field: None if provider_id else "provider returned no id",
                              sent_field: now_iso()}},
                )
            except Exception as exc:
                logger.error("Presentation %s email failed for %s: %s", kind, sub_id, exc)
                try:
                    await db.presentations.update_one(
                        {"id": sub_id},
                        {"$set": {status_field: "failed", error_field: str(exc)[:400], sent_field: now_iso()}},
                    )
                except Exception:
                    pass

        await _one(
            "delegate", sub.email,
            emailer.presentation_delegate_subject(sub.model_dump()),
            emailer.presentation_delegate_html(sub.model_dump()),
            "email_status", "email_error", "email_provider_id", "email_sent_at",
            reply_to=emailer.ADMIN_EMAIL,
        )
        await _one(
            "admin", emailer.ADMIN_EMAIL,
            emailer.presentation_host_subject(sub.model_dump()),
            emailer.presentation_host_html(sub.model_dump()),
            "admin_email_status", "admin_email_error", "admin_email_provider_id", "admin_email_sent_at",
        )
    except Exception as exc:
        logger.error("Presentation email pair failed for %s: %s", sub_id, exc)


@api_router.post("/presentations")
async def submit_presentation(body: PresentationCreate, tasks: BackgroundTasks):
    """Finalize a submission. One submission per email - enforced by a unique
    index even when two arrive at the same time. An attached presentation file
    is optional. A claimed SICT registration number is verified against the
    issued registration IDs BEFORE the presentation or its attachment is saved."""
    session = None
    if body.upload_id:
        session = await db.presentation_uploads.find_one({"upload_id": body.upload_id})
        if not session:
            detail = "Please upload your presentation before submitting." if not body.upload_id else "Upload session not found - please upload the file again"
            raise HTTPException(status_code=404, detail=detail)
        if session.get("expired"):
            raise HTTPException(status_code=410, detail="Upload session expired - please upload the file again")
        if session.get("email") != body.email:
            raise HTTPException(status_code=400, detail="Upload session does not belong to this email address")

    # verify a claimed registration number against issued Event Registration IDs
    registration_number = ""
    if body.registered == "yes":
        full_id = f"SICT27-{body.registration_number.strip().upper()}"
        try:
            issued = await db.registrations.find_one({"pass_id": full_id}, {"_id": 1})
        except Exception as exc:
            logger.error("Registration-number check could not reach the database: %s", exc)
            raise HTTPException(status_code=503, detail="We couldn't verify your registration number right now. Please try again.")
        if not issued:
            raise HTTPException(
                status_code=422,
                detail="This registration number doesn't exist. Please check the last 6 characters and try again.",
            )
        registration_number = full_id

    file_part = None
    if session:
        chunk_docs = await db.presentation_chunks.find(
            {"_id.upload_id": body.upload_id}, {"data": 1, "_id": 1}
        ).sort("_id.index", 1).to_list(length=5000)
        if not chunk_docs:
            raise HTTPException(status_code=400, detail="The presentation file did not upload - please try again")
        buf = BytesIO(b"".join(c["data"] for c in chunk_docs))
        size = buf.getbuffer().nbytes
        if size != session["size"]:
            return JSONResponse(status_code=400, content={"detail": "The uploaded file was incomplete - please retry the upload"})
        head = buf.getvalue()[:8]
        if not _magic_ok(session["file_name"], head):
            raise HTTPException(status_code=400, detail="The file content does not match a PDF, PPT or PPTX file - please check the file and try again")
        file_id = await _presentation_bucket().upload_from_stream(
            session["file_name"], buf,
            metadata={"content_type": session["content_type"], "email": body.email},
        )
        file_part = PresentationFile(file_name=session["file_name"], content_type=session["content_type"],
                                     size=size, gridfs_id=str(file_id))
    sub_id = uuid.uuid4().hex
    sub = Presentation(
        id=sub_id,
        email=body.email, salutation=body.salutation.strip(), full_name=body.full_name,
        designation=body.designation,
        hospital=body.hospital, place=body.place, state=body.state,
        mobile=body.mobile, whatsapp=body.whatsapp, registered=body.registered,
        registration_number=registration_number,
        international=body.international,
        presentation_title=body.presentation_title, remarks=body.remarks.strip(),
        file=file_part,
        storage_path=supabase_storage.object_path(sub_id, session["file_name"]) if session else "",
    )
    try:
        await db.presentations.insert_one(sub.model_dump())
    except DuplicateKeyError:
        # keep the original submission intact; the duplicate's file (uploaded
        # moments ago in this same request) is an orphaned buffer, not a record
        try:
            await _presentation_bucket().delete(ObjectId(file_part.gridfs_id))
        except Exception:
            pass
        return JSONResponse(status_code=409, content={"detail": PRESENTATION_DUPLICATE_MESSAGE})
    if session:
        await db.presentation_uploads.delete_one({"upload_id": body.upload_id})
        # transient-buffer GC: these chunk bytes belong to THIS completed upload
        # (no submission record is touched); the session doc is removed with it
        await db.presentation_chunks.delete_many({"_id.upload_id": body.upload_id})
    tasks.add_task(sync_presentation_storage_with_retry, sub.id)
    tasks.add_task(mirror_presentation_with_retry, sub.id)
    tasks.add_task(send_presentation_emails, sub.id)
    return {
        "id": sub.id, "email": sub.email, "full_name": sub.full_name,
        "presentation_title": sub.presentation_title,
        "file_name": sub.file.file_name if sub.file else None,
        "file_size": sub.file.size if sub.file else 0,
        "created_at": sub.created_at,
        "message": "Your presentation has been submitted successfully",
    }


@api_router.get("/admin/presentations")
async def admin_list_presentations(request: Request):
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    supplied = (request.headers.get("x-admin-token") or "").strip()
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Admin token required")
    docs = await db.presentations.find({}, {"_id": 0, "email_error": 0, "email_provider_id": 0}).sort("created_at", -1).to_list(500)
    return {"count": len(docs), "presentations": docs}


@api_router.get("/admin/presentations/{sub_id}/file")
async def admin_download_presentation(sub_id: str, request: Request):
    expected = (os.environ.get("ADMIN_TOKEN") or "").strip()
    supplied = (request.headers.get("x-admin-token") or "").strip()
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Admin token required")
    doc = await db.presentations.find_one({"id": sub_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Presentation not found")
    f = Presentation(**doc).file
    if not f:
        raise HTTPException(status_code=404, detail="No presentation file was attached to this submission")
    stream = BytesIO()
    await _presentation_bucket().download_to_stream(ObjectId(f.gridfs_id), stream)
    stream.seek(0)
    return StreamingResponse(
        stream,
        media_type=f.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{f.file_name}"'},
    )


app.include_router(api_router)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@app.on_event("startup")
async def start_index_build():
    app.state.index_task = asyncio.create_task(ensure_indexes())


@app.on_event("shutdown")
async def shutdown_db_client():
    app.state.index_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.index_task
    client.close()
