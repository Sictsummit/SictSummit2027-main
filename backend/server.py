import asyncio
import hashlib
import hmac
import logging
import os
import random
import re
import string
import uuid
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, APIRouter, HTTPException
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from pymongo import ASCENDING, IndexModel

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

PASS_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"

CATEGORY_FEES = {
    "Cathlab Technology": 1000,
    "Student": 1000,
    "Industry Delegates": 2000,
}

INDEXES: dict[str, list[IndexModel]] = {
    "registrations": [
        IndexModel([("email", ASCENDING)], name="email"),
        IndexModel([("pass_id", ASCENDING)], name="pass_id"),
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


app = FastAPI()
api_router = APIRouter(prefix="/api")


class Registration(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    pass_id: str = Field(default_factory=make_pass_id)
    full_name: str = ""
    hospital: str = ""
    designation: str = ""
    category: str = ""
    city: str = ""
    state: str = ""
    country: str = ""
    email: str
    mobile: str
    status: str = "pending_payment"
    fee_inr: int = 0
    payment_mode: str | None = None
    razorpay_order_id: str | None = None
    payment_id: str | None = None
    last_error: str | None = None
    already_confirmed: bool = False
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)


class RegistrationCreate(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    hospital: str = Field(min_length=2, max_length=160)
    designation: str = Field(min_length=2, max_length=120)
    category: str
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    country: str = Field(min_length=2, max_length=100)
    email: EmailStr
    mobile: str

    @field_validator('category')
    @classmethod
    def valid_category(cls, v: str) -> str:
        if v not in CATEGORY_FEES:
            raise ValueError('Select a valid category')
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


@api_router.get("/event")
async def event_config():
    return {
        "name": "SICT National Summit 2027",
        "organizer": "Society of Invasive Cardiovascular Technologists (SICT)",
        "location": "Andhra Pradesh, India",
        "dates": "Jan 29 – 31, 2027",
        "venue": "Vijayawada, Andhra Pradesh",
        "currency": "INR",
        "payment_mode": payment_mode(),
    }


@api_router.post("/registrations", response_model=Registration)
async def create_registration(payload: RegistrationCreate):
    email = payload.email.lower().strip()
    mobile = payload.mobile

    confirmed = await db.registrations.find_one({"email": email, "status": "confirmed"}, {"_id": 0})
    if confirmed:
        reg = reg_from_doc(confirmed)
        reg.already_confirmed = True
        return reg

    existing = await db.registrations.find_one(
        {"email": email, "status": {"$in": ["pending_payment", "payment_failed"]}}, {"_id": 0}
    )
    if existing:
        updates = payload.model_dump(exclude={"email"})
        updates = {k: (v.strip() if isinstance(v, str) else v) for k, v in updates.items()}
        updates["email"] = email
        updates["updated_at"] = now_iso()
        await db.registrations.update_one({"id": existing["id"]}, {"$set": updates})
        existing.update(updates)
        return reg_from_doc(existing)

    reg = Registration(
        full_name=payload.full_name.strip(),
        hospital=payload.hospital.strip(),
        designation=payload.designation.strip(),
        category=payload.category,
        city=payload.city.strip(),
        state=payload.state.strip(),
        country=payload.country.strip(),
        email=email,
        mobile=mobile,
    )
    await db.registrations.insert_one(reg.model_dump())
    return reg


@api_router.get("/registrations/{reg_id}", response_model=Registration)
async def read_registration(reg_id: str):
    return await get_reg(reg_id)


@api_router.post("/registrations/{reg_id}/checkout")
async def create_checkout(reg_id: str):
    reg = await get_reg(reg_id)
    if reg.status == "confirmed":
        return {"mode": "already", "reg": reg}

    fee_inr = CATEGORY_FEES.get(reg.category)
    if fee_inr is None:
        raise HTTPException(status_code=400, detail="Registration category is missing. Please submit the registration form again.")

    if payment_mode() == 'razorpay':
        rc = razorpay_client()
        order = rc.order.create({
            "amount": fee_inr * 100,
            "currency": "INR",
            "receipt": reg.pass_id,
            "payment_capture": 1,
        })
        await db.registrations.update_one(
            {"id": reg.id},
            {"$set": {"razorpay_order_id": order["id"], "payment_mode": "razorpay",
                      "status": "pending_payment", "last_error": None, "updated_at": now_iso()}},
        )
        key_id, _ = razorpay_keys()
        return {
            "mode": "razorpay", "key_id": key_id, "order_id": order["id"],
            "amount": fee_inr * 100, "currency": "INR", "pass_id": reg.pass_id,
            "name": reg.full_name, "email": reg.email, "contact": reg.mobile,
        }

    return {
        "mode": "test", "amount": fee_inr * 100, "currency": "INR", "pass_id": reg.pass_id,
        "name": reg.full_name, "email": reg.email, "contact": reg.mobile,
    }


@api_router.post("/registrations/{reg_id}/verify", response_model=Registration)
async def verify_payment(reg_id: str, body: VerifyBody):
    reg = await get_reg(reg_id)
    if reg.status == "confirmed":
        return reg

    key_id, key_secret = razorpay_keys()
    if not (key_id and key_secret):
        raise HTTPException(status_code=400, detail="Razorpay is not configured")

    if reg.razorpay_order_id and body.razorpay_order_id != reg.razorpay_order_id:
        raise HTTPException(status_code=400, detail="Order does not match this registration")

    expected = hmac.new(
        key_secret.encode(),
        f"{body.razorpay_order_id}|{body.razorpay_payment_id}".encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, body.razorpay_signature):
        raise HTTPException(status_code=400, detail="Payment signature verification failed")

    await db.registrations.update_one(
        {"id": reg.id},
        {"$set": {"status": "confirmed", "payment_id": body.razorpay_payment_id,
                  "payment_mode": "razorpay", "last_error": None, "updated_at": now_iso()}},
    )
    return await get_reg(reg_id)


@api_router.post("/registrations/{reg_id}/test-pay", response_model=Registration)
async def test_pay(reg_id: str, body: TestPayBody):
    if payment_mode() != 'test':
        raise HTTPException(status_code=400, detail="Test payments are disabled once Razorpay keys are configured")
    reg = await get_reg(reg_id)
    if reg.status == "confirmed":
        return reg

    if body.outcome == "success":
        update = {"status": "confirmed", "payment_id": f"test_pay_{uuid.uuid4().hex[:12]}",
                  "payment_mode": "test", "last_error": None, "updated_at": now_iso()}
    else:
        update = {"status": "payment_failed", "last_error": "Payment was declined (simulated)",
                  "updated_at": now_iso()}
    await db.registrations.update_one({"id": reg.id}, {"$set": update})
    return await get_reg(reg_id)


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
