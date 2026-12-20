"""Supabase Storage (private 'presentations' bucket) - server-side helper.

Keys are read from the environment at call time and never logged:
  SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY

Uploads use the same object path for a given submission, with x-upsert: true,
so retries replace the same object and can never duplicate files.
"""
import logging
import os
from urllib.parse import quote

import httpx

logger = logging.getLogger(__name__)

BUCKET = "presentations"
_TIMEOUT = httpx.Timeout(120)


def _storage_ready() -> bool:
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_ROLE_KEY"))


def _storage_url() -> str:
    return os.environ["SUPABASE_URL"].rstrip("/") + "/storage/v1"


def _headers(content_type: str | None = None, upsert: bool = False) -> dict:
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    if content_type:
        headers["Content-Type"] = content_type
    if upsert:
        headers["x-upsert"] = "true"
    return headers


def object_path(submission_id: str, file_name: str) -> str:
    """Stable per-submission path: retries reuse it (idempotent upserts)."""
    safe_name = quote(file_name, safe=" ._-%()")
    return f"{submission_id}/{safe_name}"


async def upload_object(path: str, data: bytes, content_type: str) -> bool:
    """Upload/replace a private object; returns True on success."""
    if not _storage_ready():
        logger.warning("Supabase Storage is not configured (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY missing)")
        return False
    url = f"{_storage_url()}/object/{BUCKET}/{quote(path, safe='/')}"
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.post(url, headers=_headers(content_type or "application/octet-stream", upsert=True), content=data)
        if r.is_success:
            return True
        logger.error("Supabase Storage upload failed (%s): %s", r.status_code, r.text[:200])
        return False
    except Exception as exc:
        logger.error("Supabase Storage upload error: %s", exc)
        return False


async def download_object(path: str) -> bytes | None:
    """Download a private object through the authenticated endpoint."""
    if not _storage_ready():
        return None
    url = f"{_storage_url()}/object/authenticated/{BUCKET}/{quote(path, safe='/')}"
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.get(url, headers=_headers(), params={"download": "true"})
        if r.is_success:
            return r.content
        logger.error("Supabase Storage download failed (%s)", r.status_code)
        return None
    except Exception as exc:
        logger.error("Supabase Storage download error: %s", exc)
        return None


async def delete_object(path: str) -> bool:
    """Remove an orphaned object (e.g. a rejected duplicate submission)."""
    if not _storage_ready():
        return False
    url = f"{_storage_url()}/object/{BUCKET}/{quote(path, safe='/')}"
    try:
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            r = await client.delete(url, headers=_headers())
        return r.is_success
    except Exception as exc:
        logger.error("Supabase Storage delete error: %s", exc)
        return False
