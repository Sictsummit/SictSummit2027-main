"""Retry pending/failed registration emails — operator script.

Run server-side (has the backend env): 
    cd /app/backend && python scripts/retry_emails.py --dry-run
    cd /app/backend && python scripts/retry_emails.py        # real retry

Only CONFIRMED registrations are processed: unpaid ones' emails are not due
until payment is confirmed. Already-delivered emails (status 'sent') are never
resent, and the same atomic exactly-once claim as the live flow is used, so no
duplicate registrations, payments or emails can be produced.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from server import _deliver_email, db, get_reg, pricing_for_reg  # noqa: E402
from database import upsert_registration  # noqa: E402


async def main(dry_run: bool, email_filter: str | None = None) -> None:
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
            if reg.email_status != "sent":
                reg = await _deliver_email(reg, "delegate")
                entry["delegate_after"] = reg.email_status
            if reg.admin_email_status != "sent":
                reg = await _deliver_email(reg, "admin")
                entry["admin_after"] = reg.admin_email_status
            await upsert_registration(reg, pricing_for_reg(reg))
        results.append(entry)
    print(f"{len(results)} confirmed registration(s) with pending/failed emails")
    for r in results:
        print(" ", r)


if __name__ == "__main__":
    _email = None
    for _a in sys.argv[1:]:
        if _a.startswith("--email="):
            _email = _a.split("=", 1)[1].strip()
    asyncio.run(main(dry_run="--dry-run" in sys.argv, email_filter=_email))
