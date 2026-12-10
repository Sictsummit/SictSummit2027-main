"""End-to-end verification script for the email fix (not a pytest file).
Runs the full matrix requested by the reviewer and prints a summary.
"""
import asyncio, os, sys, time, json
from pathlib import Path
import requests
from dotenv import load_dotenv
from sqlalchemy import select, delete

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
load_dotenv(Path(__file__).resolve().parent.parent / '.env')

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine, AsyncSession
from models import RegistrationRow
import emailer
from motor.motor_asyncio import AsyncIOMotorClient

_DB_URL = os.environ['DATABASE_URL'].replace('postgresql://', 'postgresql+asyncpg://')
BASE = os.environ.get('REACT_APP_BACKEND_URL') or open('/app/frontend/.env').read().split('REACT_APP_BACKEND_URL=')[1].split()[0]
BASE = BASE.rstrip('/')
API = f"{BASE}/api"

mongo = AsyncIOMotorClient(os.environ['MONGO_URL'])
mdb = mongo[os.environ['DB_NAME']]


async def wipe_email(email):
    """Remove delivered@resend.dev records from both Mongo and Supabase."""
    r = await mdb.registrations.delete_many({"email": email})
    engine = create_async_engine(_DB_URL, connect_args={"statement_cache_size": 0})
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with Session() as s:
        await s.execute(delete(RegistrationRow).where(RegistrationRow.email == email))
        await s.commit()
    await engine.dispose()
    return r.deleted_count


async def fetch_sb(reg_id):
    engine = create_async_engine(_DB_URL, connect_args={"statement_cache_size": 0})
    Session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with Session() as s:
            return (await s.execute(select(RegistrationRow).where(RegistrationRow.id == reg_id))).scalar_one_or_none()
    finally:
        await engine.dispose()


def payload(email, cat="Cardiovascular Technologist", acc="without_accommodation"):
    return {"full_name": "TEST Delegate", "hospital": "TEST Hospital", "designation": "Technologist",
            "category": cat, "years_experience": 5, "area_of_interest": ["Imaging"],
            "presentation_interest": "Not at present", "accommodation": acc,
            "city": "Vijayawada", "state": "AP", "country": "India",
            "email": email, "mobile": "+919876543210"}


async def wait_for(reg_id, pred, tries=30, delay=1.0):
    for _ in range(tries):
        d = await mdb.registrations.find_one({"id": reg_id}, {"_id": 0})
        if d and pred(d):
            return d
        await asyncio.sleep(delay)
    return d


async def main():
    results = {}
    # ---- A: trigger conditions ----
    print("\n=== A: trigger conditions matrix ===")
    e_a = f"TEST_trig_{int(time.time())}@example.com"
    reg = requests.post(f"{API}/registrations", json=payload(e_a)).json()
    rid = reg['id']; pid = reg['pass_id']
    print(f"[A] created {pid}")
    time.sleep(3)
    d = await mdb.registrations.find_one({"id": rid}, {"_id": 0})
    print(f"  after submit: email_status={d['email_status']} admin={d['admin_email_status']}")
    assert d['email_status'] == 'pending' and d['admin_email_status'] == 'pending', "SUBMIT must leave both pending"
    requests.post(f"{API}/registrations/{rid}/checkout")
    time.sleep(3)
    d = await mdb.registrations.find_one({"id": rid}, {"_id": 0})
    print(f"  after checkout: email_status={d['email_status']} admin={d['admin_email_status']}")
    assert d['email_status'] == 'pending' and d['admin_email_status'] == 'pending', "CHECKOUT must leave both pending"
    requests.post(f"{API}/registrations/{rid}/test-pay", json={"outcome": "failure"})
    time.sleep(3)
    d = await mdb.registrations.find_one({"id": rid}, {"_id": 0})
    print(f"  after failed-pay: status={d['status']} email={d['email_status']} admin={d['admin_email_status']}")
    assert d['status'] == 'payment_failed', f"expected payment_failed, got {d['status']}"
    assert d['email_status'] == 'pending' and d['admin_email_status'] == 'pending', "FAILED payment must NOT send emails"
    results['A_trigger_matrix'] = 'PASS'

    # ---- B: Real delivery delegate + admin ----
    print("\n=== B: real-delivery delegate (delivered@resend.dev) ===")
    deleted = await wipe_email("delivered@resend.dev")
    print(f"  wiped {deleted} pre-existing records")
    reg = requests.post(f"{API}/registrations", json=payload("delivered@resend.dev")).json()
    rid = reg['id']; pid = reg['pass_id']
    print(f"  created {pid} for delivered@resend.dev")
    requests.post(f"{API}/registrations/{rid}/checkout")
    requests.post(f"{API}/registrations/{rid}/test-pay", json={"outcome": "success", "method": "upi"})
    d = await wait_for(rid, lambda x: x['status'] == 'confirmed' and x['email_status'] in ('sent', 'failed') and x['admin_email_status'] in ('sent', 'failed'), tries=40)
    print(f"  final: delegate={d['email_status']} provider={d.get('email_provider_id')} admin={d['admin_email_status']} admin_provider={d.get('admin_email_provider_id')}")
    print(f"         delegate_error={d.get('email_error')}")
    print(f"         admin_error={d.get('admin_email_error')}")
    results['B_delegate'] = d['email_status']
    results['B_admin'] = d['admin_email_status']
    results['B_delegate_provider'] = d.get('email_provider_id')
    results['B_admin_provider'] = d.get('admin_email_provider_id')
    # Capture pass_id for log grep
    results['B_pass_id'] = pid

    # Check Supabase mirror
    sb = await fetch_sb(rid)
    if sb:
        print(f"  Supabase mirror: reg_status={sb.registration_status} email={sb.email_status} admin={sb.admin_email_status} pm={sb.payment_method} ref={sb.payment_reference} total={sb.total_amount}")
        results['B_supabase'] = {
            'registration_status': sb.registration_status,
            'email_status': sb.email_status,
            'admin_email_status': sb.admin_email_status,
            'payment_method': sb.payment_method,
            'has_ref': bool(sb.payment_reference),
            'total_amount': sb.total_amount,
            'ticket_type': sb.ticket_type,
        }

    # ---- C: exactly-once on repeat test-pay ----
    print("\n=== C: exactly-once (repeat test-pay) ===")
    sent_at1 = d.get('email_sent_at'); pr1 = d.get('email_provider_id')
    asent1 = d.get('admin_email_sent_at'); apr1 = d.get('admin_email_provider_id')
    requests.post(f"{API}/registrations/{rid}/test-pay", json={"outcome": "success", "method": "upi"})
    requests.post(f"{API}/registrations/{rid}/test-pay", json={"outcome": "success", "method": "upi"})
    time.sleep(6)
    d2 = await mdb.registrations.find_one({"id": rid}, {"_id": 0})
    print(f"  after 2x repeat: delegate sent_at same? {d2.get('email_sent_at')==sent_at1} provider same? {d2.get('email_provider_id')==pr1}")
    print(f"                   admin    sent_at same? {d2.get('admin_email_sent_at')==asent1} provider same? {d2.get('admin_email_provider_id')==apr1}")
    results['C_exactly_once_delegate'] = (d2.get('email_sent_at')==sent_at1 and d2.get('email_provider_id')==pr1)
    results['C_exactly_once_admin'] = (d2.get('admin_email_sent_at')==asent1 and d2.get('admin_email_provider_id')==apr1)

    # ---- D: Email content build ----
    print("\n=== D: email content build ===")
    from server import pricing_for_reg, reg_from_doc
    reg_obj = reg_from_doc(d2)
    pricing = pricing_for_reg(reg_obj)
    dhtml = emailer.registration_email_html(reg_obj, pricing)
    ahtml = emailer.admin_email_html(reg_obj, pricing)
    checks_d = {
        'has_reg_id': reg_obj.pass_id in dhtml,
        'has_name': reg_obj.full_name in dhtml,
        'has_category': reg_obj.category in dhtml,
        'has_acc_label': 'Without Accommodation' in dhtml,
        'has_amount': '₹5,900' in dhtml or '5,900' in dhtml,
        'has_subject_match': emailer.EMAIL_SUBJECT == 'SCIT Summit – Registration Confirmation',
        'has_branding': 'SCIT Summit' in dhtml,
    }
    checks_a = {
        'has_reg_id': reg_obj.pass_id in ahtml,
        'has_txn_id': (reg_obj.payment_id or '') in ahtml,
        'has_status': 'Confirmed' in ahtml,
        'has_payment_method': 'UPI' in ahtml,
        'has_mobile': reg_obj.mobile in ahtml,
        'has_designation': reg_obj.designation in ahtml,
        'admin_subject': emailer.admin_email_subject(reg_obj).startswith('New Registration – '),
    }
    try:
        emailer._assert_safe_email(emailer.EMAIL_SUBJECT, dhtml)
        emailer._assert_safe_email(emailer.admin_email_subject(reg_obj), ahtml)
        checks_d['safe_gate'] = True; checks_a['safe_gate'] = True
    except Exception as e:
        checks_d['safe_gate'] = f"FAIL {e}"
    print("  delegate:", checks_d)
    print("  admin   :", checks_a)
    results['D_delegate_html'] = checks_d
    results['D_admin_html'] = checks_a

    # ---- E: pending resubmit no-send ----
    print("\n=== E: pending resubmit must not send ===")
    e_e = f"TEST_resub_{int(time.time())}@example.com"
    r1 = requests.post(f"{API}/registrations", json=payload(e_e)).json()
    time.sleep(3)
    r2 = requests.post(f"{API}/registrations", json=payload(e_e, acc="without_accommodation")).json()
    time.sleep(3)
    d = await mdb.registrations.find_one({"id": r1['id']}, {"_id": 0})
    print(f"  same id reused: {r2['id']==r1['id']}, email_status={d['email_status']} admin={d['admin_email_status']}")
    results['E_resubmit_no_send'] = (r2['id']==r1['id'] and d['email_status']=='pending' and d['admin_email_status']=='pending')

    print("\n=== RESULTS ===")
    print(json.dumps(results, indent=2, default=str))


asyncio.run(main())
