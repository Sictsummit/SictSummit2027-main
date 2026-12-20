"""Retry pending/failed registration emails and presentation mirrors - operator script.

Run server-side (has the backend env):
    cd /app/backend && python scripts/retry_emails.py --dry-run
    cd /app/backend && python scripts/retry_emails.py              # real retry
    cd /app/backend && python scripts/retry_emails.py --mirror-only
    cd /app/backend && python scripts/retry_emails.py --email=someone@example.com

Only CONFIRMED registrations are processed: unpaid ones' emails are not due
until payment is confirmed. Already-delivered emails (status 'sent') are never
resent, and the same atomic exactly-once claim as the live flow is used, so no
duplicate registrations, payments or emails can be produced. Presentation
submissions pending a Supabase mirror write are re-mirrored by submission ID
(upserts cannot duplicate rows).
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import _deliver_email, db, get_reg, pricing_for_reg, sync_presentation_storage_with_retry  # noqa: E402
from database import upsert_registration, upsert_presentation  # noqa: E402


async def main(dry_run: bool, email_filter: str | None = None, mirror_only: bool = False) -> None:
    if not mirror_only:
        query = {"status": "confirmed", "$or": [
            {"email_status": {"$in": ["pending", "failed"]}},
            {"admin_email_status": {"$in": ["pending", "failed"]}},
        ]}
        if email_filter:
            query["email"] = email_filter
        results = []
        async for doc in db.registrations.find(query, {"_id": 0}):
            from server import Registration
            reg = Registration(**doc)
            entry = {"id": reg.id, "registration_id": reg.pass_id, "email": reg.email,
                     "delegate": reg.email_status, "admin": reg.admin_email_status}
            if not dry_run:
                try:
                    if reg.email_status != "sent":
                        reg = await _deliver_email(reg, "delegate")
                        entry["delegate_after"] = reg.email_status
                    if reg.admin_email_status != "sent":
                        reg = await _deliver_email(reg, "admin")
                        entry["admin_after"] = reg.admin_email_status
                    await upsert_registration(reg, pricing_for_reg(reg))
                except Exception as exc:
                    entry["error"] = str(exc)[:300]
            results.append(entry)
        print(f"{len(results)} confirmed registration(s) with pending/failed emails")
        for r in results:
            print(" ", r)

    # re-mirror presentation submissions whose Supabase write is pending/failed
    pending = [d async for d in db.presentations.find({"$or": [
        {"mirror_status": {"$in": ["pending", "failed"]}},
        {"mirror_status": None}]}, {"_id": 0})]
    synced = 0
    for doc in pending:
        if dry_run:
            synced += 1
            continue
        try:
            if await upsert_presentation(doc):
                await db.presentations.update_one({"id": doc["id"]}, {"$set": {"mirror_status": "synced"}})
                synced += 1
        except Exception as exc:
            print(f"  mirror retry error for {doc.get('id')}: {str(exc)[:200]}")
    print(f"{len(pending)} presentation submission(s) pending mirror; {synced} synced")

    # re-upload presentation files whose Supabase Storage copy is pending/failed
    storage_pending = [d async for d in db.presentations.find({"$or": [
        {"storage_status": {"$in": ["pending", "failed"]}},
        {"storage_status": None}]}, {"_id": 0})]
    restored = 0
    for doc in storage_pending:
        if dry_run:
            restored += 1
            continue
        try:
            await sync_presentation_storage_with_retry(doc["id"])
            check = await db.presentations.find_one({"id": doc["id"]}, {"storage_status": 1})
            if check and check.get("storage_status") == "synced":
                restored += 1
        except Exception as exc:
            print(f"  storage retry error for {doc.get('id')}: {str(exc)[:200]}")
    print(f"{len(storage_pending)} presentation file(s) pending Storage copy; {restored} synced")


if __name__ == "__main__":
    _email = None
    for _a in sys.argv[1:]:
        if _a.startswith("--email="):
            _email = _a.split("=", 1)[1].strip()
    asyncio.run(main(
        dry_run="--dry-run" in sys.argv,
        email_filter=_email,
        mirror_only="--mirror-only" in sys.argv,
    ))
