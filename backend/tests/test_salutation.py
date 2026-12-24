"""Salutation feature: required dropdown on the Submit Presentation form.

- The form field is required client-side; the FastAPI backend rejects missing
  or off-list values with 'Please choose a salutation.'
- The chosen salutation is saved as its own field in MongoDB AND mirrored to
  the Supabase presentation_submissions table (same submission id)
- The host notification and the admin API show it alongside the name; the
  delegate confirmation greets 'Dear Dr. Rao,' style
- Legacy submissions without a salutation keep displaying the name exactly as
  originally submitted (no crash, no invented title)
"""
import os
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(Path(__file__).resolve().parent.parent / '.env')

import requests  # noqa: E402
import pymongo  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break
API = f"{BASE_URL}/api"
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "sict-preview-admin-token")


def _email():
    return f"TEST_salut_{uuid.uuid4().hex[:8]}@example.com"


def _body(email, salutation="Dr.", **over):
    body = {
        "email": email,
        "salutation": salutation,
        "full_name": "TEST Salutation Rao",
        "designation": "Consultant",
        "hospital": "TEST Hospital",
        "place": "TEST City",
        "state": "Kerala",
        "mobile": "9999999902",
        "whatsapp": "9999999902",
        "registered": "not_yet",
        "registration_number": "",
        "international": "no",
        "presentation_title": "TEST Salutation Feature Verification",
        "remarks": "",
        "upload_id": "",
    }
    body.update(over)
    return body


def _mongo():
    return pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


class TestSalutationValidation:
    def test_missing_salutation_422(self):
        body = _body(_email())
        body.pop("salutation")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 422, r.text
        assert "Please choose a salutation." in r.text

    def test_blank_salutation_422(self):
        r = requests.post(f"{API}/presentations", json=_body(_email(), salutation=""), timeout=20)
        assert r.status_code == 422, r.text
        assert "Please choose a salutation." in r.text

    def test_off_list_salutation_422(self):
        r = requests.post(f"{API}/presentations", json=_body(_email(), salutation="Sir."), timeout=20)
        assert r.status_code == 422, r.text
        assert "Please choose a salutation." in r.text

    def test_all_five_options_accepted(self):
        for sal in ("Mr.", "Ms.", "Mrs.", "Dr.", "Prof."):
            email = _email()
            r = requests.post(f"{API}/presentations", json=_body(email, salutation=sal), timeout=20)
            assert r.status_code == 200, f"{sal}: {r.text}"
            doc = _mongo().presentations.find_one({"email": email.lower()}, {"_id": 0, "salutation": 1})
            assert doc["salutation"] == sal

    def test_salutation_surrounding_spaces_trimmed(self):
        email = _email()
        r = requests.post(f"{API}/presentations", json=_body(email, salutation="  Dr.  "), timeout=20)
        assert r.status_code == 200, r.text
        doc = _mongo().presentations.find_one({"email": email.lower()}, {"_id": 0, "salutation": 1})
        assert doc["salutation"] == "Dr."


class TestSalutationPersistence:
    def test_saved_in_mongo_and_supabase(self):
        email = _email()
        r = requests.post(f"{API}/presentations", json=_body(email, salutation="Prof."), timeout=20)
        assert r.status_code == 200, r.text
        sub_id = r.json()["id"]
        doc = _mongo().presentations.find_one({"id": sub_id}, {"_id": 0, "salutation": 1, "full_name": 1})
        assert doc["salutation"] == "Prof."
        assert doc["full_name"] == "TEST Salutation Rao"

        import asyncio
        import asyncpg

        async def fetch():
            conn = await asyncpg.connect(os.environ["DATABASE_URL"], statement_cache_size=0)
            try:
                return await conn.fetchrow(
                    "SELECT salutation, full_name FROM presentation_submissions WHERE id=$1", sub_id)
            finally:
                await conn.close()

        row = None
        for _ in range(15):  # the Supabase mirror is a background task with backoff
            row = asyncio.run(fetch())
            if row:
                break
            time.sleep(2)
        assert row is not None, "Supabase mirror row missing"
        assert row["salutation"] == "Prof."
        assert row["full_name"] == "TEST Salutation Rao"

    def test_admin_api_shows_salutation(self):
        email = _email()
        r = requests.post(f"{API}/presentations", json=_body(email, salutation="Ms."), timeout=20)
        assert r.status_code == 200, r.text
        g = requests.get(f"{API}/admin/presentations", headers={"x-admin-token": ADMIN_TOKEN}, timeout=20)
        assert g.status_code == 200, g.text
        entry = next(p for p in g.json()["presentations"] if p["email"] == email.lower())
        assert entry["salutation"] == "Ms."

    def test_admin_api_requires_token(self):
        r = requests.get(f"{API}/admin/presentations", timeout=20)
        assert r.status_code == 403


class TestSalutationEmails:
    def test_delegate_greeting_with_salutation(self):
        from emailer import presentation_delegate_html
        html = presentation_delegate_html({"full_name": "Rao", "salutation": "Dr.",
                                           "presentation_title": "T", "file": None})
        assert "Dear Dr. Rao," in html

    def test_delegate_greeting_without_salutation_is_legacy(self):
        from emailer import presentation_delegate_html
        html = presentation_delegate_html({"full_name": "Rao", "presentation_title": "T", "file": None})
        assert "Dear Rao," in html
        assert "None" not in html

    def test_host_email_shows_salutation_alongside_name(self):
        from emailer import presentation_host_html
        html = presentation_host_html({"full_name": "Rao", "salutation": "Dr.", "email": "x@y.com",
                                       "mobile": "9", "whatsapp": "9", "designation": "Consultant",
                                       "hospital": "Test Hospital", "registered": "not_yet",
                                       "registration_number": "", "international": "no",
                                       "presentation_title": "T", "remarks": "", "file": None,
                                       "created_at": "now"})
        assert ">Dr. Rao<" in html      # Full Name row shows salutation + name
        assert ">Dr.<" in html          # dedicated Salutation row

    def test_legacy_submission_keeps_submitted_name(self):
        from emailer import presentation_host_html, _presentation_display_name
        sub = {"full_name": "Bala A R V", "salutation": ""}
        assert _presentation_display_name(sub) == "Bala A R V"
        html = presentation_host_html({**sub, "email": "x@y.com", "mobile": "9", "whatsapp": "9",
                                       "designation": "Technologist", "hospital": "Test Hospital",
                                       "registered": "not_yet", "registration_number": "",
                                       "international": "no", "presentation_title": "T",
                                       "remarks": "", "file": None, "created_at": "now"})
        assert ">Bala A R V<" in html   # exactly as originally submitted
        assert ">-<" in html            # salutation row shows '-' for legacy rows

    def test_legacy_mongo_doc_still_parses(self):
        import server
        legacy = {
            "id": uuid.uuid4().hex, "email": f"TEST_legacy_{uuid.uuid4().hex[:6]}@example.com",
            "full_name": "TEST Legacy Delegate", "designation": "Technologist",
            "hospital": "TEST Hospital", "place": "City", "state": "Kerala",
            "mobile": "9999999903", "whatsapp": "9999999903", "registered": "not_yet",
            "registration_number": "", "presentation_title": "TEST Legacy Parse Check",
            "remarks": "", "file": None, "storage_path": "", "storage_status": "synced",
            "mirror_status": "synced", "created_at": "2026-12-01T00:00:00+00:00",
        }
        parsed = server.Presentation(**legacy)
        assert parsed.salutation == ""
        assert parsed.full_name == "TEST Legacy Delegate"
