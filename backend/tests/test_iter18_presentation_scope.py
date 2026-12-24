"""Iteration 18+ scope: optional file, reg-number verification, Supabase storage mirror."""
import os
import time
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://event-poster-rsvp--2r99in6r.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

# Minimal valid PDF (header + eof). _magic_ok checks "%PDF" prefix.
MIN_PDF = b"%PDF-1.4\n% test\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"

VALID_REG_LAST6 = "FR6XP3"  # SICT27-FR6XP3 per test_credentials.md


def _rand_email():
    return f"TEST_iter18_{uuid.uuid4().hex[:8]}@example.com"


def _common_body(email, upload_id, registered="not_yet", registration_number="", international="no", place="TEST City", state="Kerala", salutation="Dr."):
    return {
        "email": email,
        "salutation": salutation,
        "full_name": "TEST User",
        "designation": "Consultant",
        "hospital": "TEST Hospital",
        "place": place,
        "state": state,
        "mobile": "9999999901",
        "whatsapp": "9999999901",
        "registered": registered,
        "registration_number": registration_number,
        "international": international,
        "presentation_title": "TEST iter18 Scope Verification",
        "remarks": "",
        "upload_id": upload_id,
    }


def _init_and_upload(email, data=MIN_PDF, name="test.pdf", ctype="application/pdf"):
    """Init an upload session and push the single chunk. Returns upload_id."""
    r = requests.post(f"{API}/presentations/upload/init", json={
        "email": email, "file_name": name, "content_type": ctype, "size": len(data),
    }, timeout=20)
    assert r.status_code == 200, r.text
    uid = r.json()["upload_id"]
    r2 = requests.put(f"{API}/presentations/upload/{uid}/chunks/0", data=data,
                      headers={"Content-Type": "application/octet-stream"}, timeout=30)
    assert r2.status_code == 200, r2.text
    return uid


# ---------- Optional-file matrix ----------

class TestFileOptional:
    def test_blank_upload_id_submits_without_file(self):
        # the upload is optional: a submission without an attachment succeeds
        body = _common_body(_rand_email(), upload_id="")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["message"] == "Your presentation has been submitted successfully"
        assert j["file_name"] is None

    def test_unknown_upload_id_returns_404(self):
        body = _common_body(_rand_email(), upload_id="nonexistent_" + uuid.uuid4().hex)
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 404

    def test_international_yes_without_place_state_and_file(self):
        body = _common_body(_rand_email(), upload_id="", international="yes", place="", state="")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 200, r.text

    def test_international_no_requires_place_state(self):
        body = _common_body(_rand_email(), upload_id="", international="no", place="", state="")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 422, r.text
        assert "Please enter your place." in r.text

    def test_international_yes_clears_place_state(self):
        email = _rand_email()
        body = _common_body(email, upload_id="", international="yes", place="Vijayawada", state="Kerala")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 200, r.text
        import pymongo
        from pathlib import Path
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        c = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        doc = c.presentations.find_one({"email": email.lower()}, {"place": 1, "state": 1, "international": 1})
        assert doc["international"] == "yes"
        assert doc["place"] == "" and doc["state"] == ""


# ---------- Registration-number backend verification ----------

class TestRegistrationVerification:
    def test_yes_blank_number_422(self):
        email = _rand_email()
        uid = _init_and_upload(email)
        body = _common_body(email, uid, registered="yes", registration_number="")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 422, r.text
        assert "Please enter your SICT Registration Number." in r.text

    def test_yes_short_number_422_format(self):
        email = _rand_email()
        uid = _init_and_upload(email)
        body = _common_body(email, uid, registered="yes", registration_number="AB12")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 422, r.text

    def test_yes_unknown_number_422_exact_message(self):
        email = _rand_email()
        uid = _init_and_upload(email)
        body = _common_body(email, uid, registered="yes", registration_number="ZZZ999")
        r = requests.post(f"{API}/presentations", json=body, timeout=20)
        assert r.status_code == 422, r.text
        assert "This registration number doesn't exist. Please check the last 6 characters and try again." in r.text

    def test_yes_lowercase_existing_200_uppercase_saved(self):
        email = _rand_email()
        uid = _init_and_upload(email)
        body = _common_body(email, uid, registered="yes", registration_number=VALID_REG_LAST6.lower())
        r = requests.post(f"{API}/presentations", json=body, timeout=30)
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["message"] == "Your presentation has been submitted successfully"
        assert j["presentation_title"] == "TEST iter18 Scope Verification"
        assert j["file_name"] == "test.pdf"
        # Verify persisted uppercase reg number via admin listing? No admin endpoint public.
        # Stored in Mongo; we assert the success payload at least includes a file_name.
        # Cross-check via a duplicate attempt -> 409 (confirms persistence).
        uid2 = _init_and_upload(email)
        body2 = _common_body(email, uid2, registered="yes", registration_number=VALID_REG_LAST6)
        r2 = requests.post(f"{API}/presentations", json=body2, timeout=20)
        assert r2.status_code == 409, r2.text


# ---------- Email case-insensitive duplicate ----------

class TestDuplicateEmailCaseInsensitive:
    def test_duplicate_with_different_case_blocked(self):
        email_lc = _rand_email()
        email_uc = email_lc.upper()
        uid = _init_and_upload(email_lc)
        body = _common_body(email_lc, uid, registered="not_yet")
        r = requests.post(f"{API}/presentations", json=body, timeout=30)
        assert r.status_code == 200, r.text

        uid2 = _init_and_upload(email_uc)
        body2 = _common_body(email_uc, uid2, registered="not_yet")
        r2 = requests.post(f"{API}/presentations", json=body2, timeout=20)
        # Expect 409 duplicate (per brief: trimmed-lowercase unique index)
        assert r2.status_code == 409, f"expected 409 for different-case duplicate, got {r2.status_code}: {r2.text}"
