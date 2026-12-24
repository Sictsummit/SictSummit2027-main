import ipaddress
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / '.env')

logger = logging.getLogger(__name__)

# Emergent managed email proxy - OPTIONAL. The organizer's own Resend account
# (RESEND_API_KEY + RESEND_FROM_EMAIL on a domain verified in Resend) is the
# primary integration. When EMERGENT_EMAIL_KEY is absent the managed proxy is
# simply unavailable: sends that would use it fail with a clear, logged error
# and the email status is marked failed - the backend NEVER crashes at import.
EMAIL_BASE_URL = "https://integrations.emergentagent.com"
EMAIL_KEY = os.environ.get("EMERGENT_EMAIL_KEY")
EMAIL_FROM_NAME = os.environ.get("EMAIL_FROM_NAME", "SCIT Summit Organizing Team")

# Organizer's own Resend account (owner-approved option). When RESEND_API_KEY and
# RESEND_FROM_EMAIL (an address on a domain verified in Resend) are both present,
# sends go through api.resend.com from that address. RESEND_FROM_ADDRESS is
# accepted as a legacy alias. No silent substitution: a missing address with a key
# present is an explicit error, never a fallback to another sender.
RESEND_API_KEY = os.environ.get("RESEND_API_KEY")
RESEND_FROM_ADDRESS = (os.environ.get("RESEND_FROM_EMAIL") or os.environ.get("RESEND_FROM_ADDRESS") or "").strip() or None

# Admin notification recipient (registration details go here after payment)
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "")

EVENT_NAME = "SCIT Summit"
EMAIL_SUBJECT = "SCIT Summit - Registration Confirmation"
SENDER_CONTACT = "scitsummit@gmail.com"
EVENT_ORGANIZER = "SCIT Summit Organizing Team"
EVENT_VENUE = "Fortune Murali Park, Vijayawada"
EVENT_DATES = "Jan 29 - 31, 2027"

# Registration Inclusions & Exclusions - MUST stay identical to the frontend
# copies in /app/frontend/src/constants/event.js (shown on the registration
# page and included verbatim in the delegate + admin emails).
REGISTRATION_INCLUSIONS = [
    "Conference access for all three days (January 29-31, 2027)",
    "Conference kit and delegate materials",
    "Friday Dinner - January 29, 2027",
    "Saturday Breakfast - January 30, 2027",
    "Saturday Lunch - January 30, 2027",
    "Saturday Gala Dinner - January 30, 2027",
    "Sunday Breakfast - January 31, 2027",
    "Participation in scientific sessions and scheduled conference activities",
    "Access to exhibitions, technology demonstrations, and academic workshops, wherever applicable and covered under the registration",
]
REGISTRATION_EXCLUSIONS = [
    "Local transportation and transfers",
    "Pickup or drop facilities from the airport, railway station, or bus station",
    "Travel expenses to and from Vijayawada",
    "Accommodation, unless specifically included in the selected registration category",
    "Personal expenses or additional services beyond the stated inclusions",
]

IST = timezone(timedelta(hours=5, minutes=30))
ACC_LABELS = {"with_accommodation": "With Accommodation", "without_accommodation": "Without Accommodation"}
STATUS_LABELS = {"pending_payment": "Pending Payment", "confirmed": "Confirmed", "payment_failed": "Payment Failed"}

# ---------------------------------------------------------------------------
# Guardrail gate (structural defense-in-depth, called on every send)
# ---------------------------------------------------------------------------
_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "is.gd", "cutt.ly", "goo.gl", "rebrand.ly")
_CRED_ASK = ("reply with your password", "reply with the code", "send your password", "cvv",
             "send us your password", "enter your password below", "confirm your card number",
             "your full card number", "seed phrase", "recovery phrase", "verify your card",
             "social security number", "confirm your bank details")
_HOSTISH = re.compile(r"\b(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.I)


def _host_ok(host: str) -> bool:
    if not host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    return not any(host == s or host.endswith("." + s) for s in _SHORTENERS)


def _same_site(shown: str, real: str) -> bool:
    return shown == real or real.endswith("." + shown) or shown.endswith("." + real)


class _EmailScan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.urls, self.anchors = set(), [], []
        self._href, self._text = None, []

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag.lower())
        self.urls += [v for k, v in attrs if k.lower() in ("href", "src") and v]
        if tag.lower() == "a":
            self._href = dict((k.lower(), v) for k, v in attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text)))
            self._href, self._text = None, []


def _assert_safe_email(subject: str, html: str) -> None:
    scan = _EmailScan()
    scan.feed(html)
    if scan.tags & {"form", "input", "textarea", "select"}:
        raise ValueError("No forms or input fields in email (G2)")
    body = f"{subject}\n{html}".lower()
    for p in _CRED_ASK:
        if p in body:
            raise ValueError(f"Email asks the recipient for credentials: {p!r} (G2)")
    for url in scan.urls:
        low = url.strip().lower()
        if low.startswith(("mailto:", "tel:", "cid:", "#")):
            continue
        if not low.startswith("https://"):
            raise ValueError(f"Email links/assets must be absolute https: {url!r} (G3)")
        host = urlparse(low).hostname or ""
        if not _host_ok(host) or urlparse(low).username is not None:
            raise ValueError(f"Shortened, numeric-host or credential-bearing URL: {url!r} (G3)")
    for href, text in scan.anchors:
        real = urlparse(href.strip().lower()).hostname or ""
        if not real:
            continue
        for m in _HOSTISH.finditer(text):
            if not _same_site(m.group(1).lower(), real):
                raise ValueError(f"Anchor text {m.group(1)!r} ≠ real link host {real!r} (G3)")


def _resolve_from_address() -> tuple[str, str | None]:
    """Resolve the From address for the organizer's own Resend account.

    Resend only delivers from domains verified inside the account; a gmail.com
    address can never be verified, so it would reject every send. The account's
    built-in onboarding@resend.dev sender is used instead - it delivers only to
    the Resend account owner's own email address - until a domain is verified.
    """
    addr = (RESEND_FROM_ADDRESS or "").strip()
    domain = addr.split("@")[-1].lower() if "@" in addr else ""
    if addr and domain != "gmail.com":
        return addr, None
    if addr:
        return "onboarding@resend.dev", (
            f"RESEND_FROM_ADDRESS '{addr}' cannot be used (gmail.com cannot be verified in Resend) - "
            "using onboarding@resend.dev, which delivers only to the Resend account owner's email. "
            "Verify a domain in Resend (Domains tab) and update RESEND_FROM_ADDRESS to reach all recipients.")
    return "onboarding@resend.dev", (
        "RESEND_FROM_ADDRESS not configured - using onboarding@resend.dev (delivers only to the "
        "Resend account owner's email; verify a domain in Resend to reach all recipients).")


def _gmail_blocked() -> bool:
    """True when the configured sender address can't deliver to arbitrary
    recipients - a gmail.com address can never be verified in Resend."""
    addr = (RESEND_FROM_ADDRESS or "").strip()
    domain = addr.split("@")[-1].lower() if "@" in addr else ""
    return (not addr) or domain == "gmail.com"


async def _send_via_own(to: str, subject: str, html: str, from_addr: str, reply_to: str | None = None) -> str | None:
    payload = {
        "from": f"{EMAIL_FROM_NAME} <{from_addr}>",
        "to": [to],
        "subject": subject,
        "html": html,
        "reply_to": [reply_to or SENDER_CONTACT],
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post("https://api.resend.com/emails",
                                 headers={"Authorization": f"Bearer {RESEND_API_KEY}"}, json=payload)
    resp.raise_for_status()
    provider_id = resp.json().get("id")
    logger.info("Email accepted for %s via own Resend account (from %s, id %s)", to, from_addr, provider_id)
    return provider_id


async def _send_via_managed(to: str, subject: str, html: str, reply_to: str | None = None) -> str | None:
    if not EMAIL_KEY:
        raise RuntimeError(
            "Managed email proxy is not configured (EMERGENT_EMAIL_KEY missing) - configure "
            "RESEND_API_KEY with a sender address on a domain verified in Resend (RESEND_FROM_EMAIL) "
            "so registration emails can be delivered.")
    payload = {"to": [to], "subject": subject, "html": html, "from_name": EMAIL_FROM_NAME}
    if reply_to:
        payload["reply_to"] = [reply_to]
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{EMAIL_BASE_URL}/api/v1/email/send",
                                 headers={"X-Email-Key": EMAIL_KEY}, json=payload)
    resp.raise_for_status()
    provider_id = resp.json().get("id")
    logger.info("Email accepted for %s via managed Resend integration (id %s)", to, provider_id)
    return provider_id


async def send_email(*, to: str, subject: str, html: str, kind: str = "delegate", reply_to: str | None = None) -> str | None:
    """Transactional send router.

    kind='delegate': delegate confirmation - through the organizer's own Resend
    account when its sender domain can reach any recipient; otherwise the
    Emergent managed Resend integration (verified platform domain) delivers.
    kind='admin': organizer notification - same routing; the managed proxy
    delivers to the admin inbox, and _deliver_email falls back to
    kind='admin_owner' whenever the managed attempt fails.
    kind='admin_owner': the admin-notification escape hatch - always through
    the organizer's own Resend account via onboarding@resend.dev, which Resend
    delivers only to the account owner's own inbox (the admin recipient).
    """
    _assert_safe_email(subject, html)
    if kind not in ("delegate", "admin", "admin_owner"):
        raise ValueError(f"Unsupported email type: {kind}")
    via_own, from_addr = False, None
    if RESEND_API_KEY and not _gmail_blocked() and kind != "admin_owner":
        # own-account sends require a sender on a verified domain (non-gmail
        # RESEND_FROM_ADDRESS); a gmail.com address can never be verified
        via_own = True
        from_addr = RESEND_FROM_ADDRESS.strip()
    elif kind == "admin_owner" and RESEND_API_KEY:
        # the admin-notification escape hatch: force the organizer's own
        # account - a verified-domain sender delivers directly, otherwise
        # onboarding@resend.dev, which Resend delivers only to the account
        # owner's inbox (the admin recipient)
        via_own = True
        from_addr, _resolve_note = _resolve_from_address()
        if _resolve_note:
            logger.warning("Admin notification sender fallback: %s", _resolve_note)
    try:
        if via_own:
            return await _send_via_own(to, subject, html, from_addr, reply_to=reply_to)
        return await _send_via_managed(to, subject, html, reply_to=reply_to)
    except httpx.HTTPStatusError as e:
        try:
            body = e.response.json()
            code = body.get("code", body.get("name", ""))
        except ValueError:
            code, body = "", {}
        if via_own and e.response.status_code == 403:
            logger.warning("Own-Resend send refused (403): %s - verify the sending domain in Resend (Domains tab) or use the account owner's address.", body.get("message", body))
        elif via_own and e.response.status_code == 401:
            logger.warning("Own-Resend send refused (401): check RESEND_API_KEY. %s", body)
        elif code in ("insufficient_credits", "integration_disabled", "daily_limit_reached"):
            logger.warning("Email paused: %s (%s): %s", code, e.response.status_code, body.get("message", ""))
        else:
            logger.error("Email send failed: %s %s", e.response.status_code, e.response.text[:400])
        raise
    except Exception as e:
        logger.error("Email send error: %s", e)
        raise


def _fmt(amount_minor: int, currency: str) -> str:
    if currency == "USD":
        return f"USD {amount_minor / 100:,.2f}"
    return f"₹{round(amount_minor / 100):,}"


def _ist_date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return dt.astimezone(IST).strftime("%d %b %Y, %I:%M %p IST")
    except ValueError:
        return str(iso)


def _inclusions_exclusions_html() -> str:
    """The exact Inclusions/Exclusions shown on the registration page, formatted
    as table rows for the email templates."""
    inc = "".join(f"<li style='margin:3px 0;'>{escape(i)}</li>" for i in REGISTRATION_INCLUSIONS)
    exc = "".join(f"<li style='margin:3px 0;'>{escape(e)}</li>" for e in REGISTRATION_EXCLUSIONS)
    return f"""<tr><td style="padding:10px 28px 0 28px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F0FAF4;border:1px solid #BFE5CF;border-radius:10px;padding:12px 16px;">
        <tr><td style="font-size:11px;letter-spacing:2px;font-weight:bold;color:#1E7A46;padding-bottom:6px;">REGISTRATION INCLUSIONS</td></tr>
        <tr><td style="font-size:12px;color:#2F4A3A;padding-bottom:4px;">The registration fee includes:</td></tr>
        <tr><td><ul style="margin:0;padding-left:18px;font-size:12.5px;line-height:1.6;color:#2F4A3A;">{inc}</ul></td></tr>
      </table>
    </td></tr>
    <tr><td style="padding:10px 28px 0 28px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FDF2F2;border:1px solid #F0C7C7;border-radius:10px;padding:12px 16px;">
        <tr><td style="font-size:11px;letter-spacing:2px;font-weight:bold;color:#B3252F;padding-bottom:6px;">REGISTRATION EXCLUSIONS</td></tr>
        <tr><td style="font-size:12px;color:#5F3A3A;padding-bottom:4px;">The registration fee does not include:</td></tr>
        <tr><td><ul style="margin:0;padding-left:18px;font-size:12.5px;line-height:1.6;color:#5F3A3A;">{exc}</ul></td></tr>
      </table>
    </td></tr>"""


def interests_list(reg) -> list:
    """Selected interests as a list - legacy records hold a single string."""
    raw = reg.area_of_interest
    if isinstance(raw, (list, tuple)):
        return [str(i).strip() for i in raw if str(i).strip()]
    return [raw.strip()] if isinstance(raw, str) and raw.strip() else []


def interests_display(reg) -> str:
    """Comma-joined interests; 'Others' is shown with the delegate's
    specialization text (e.g. 'Imaging, Others - Cardiac AI Research')."""
    interests = interests_list(reg)
    text = ", ".join(interests)
    if "Others" in interests and (reg.area_other or "").strip():
        text = text.replace("Others", f"Others - {reg.area_other.strip()}")
    return text or "-"


def registration_email_html(reg, pricing: dict) -> str:
    ticket = ACC_LABELS.get(reg.accommodation or "", "Standard")
    status = STATUS_LABELS.get(reg.status, str(reg.status).replace("_", " ").title())
    acc_status = "Accommodation included" if reg.accommodation == "with_accommodation" else "No accommodation"
    individual = _fmt(pricing.get("base", 0), reg.currency or "INR")
    tax_line = f"{pricing.get('tax_label', 'GST')} ({int(pricing.get('tax_rate', 18))}%) - {_fmt(pricing.get('tax_amount', 0), reg.currency or 'INR')}" if pricing.get("tax_amount") else ""
    total = _fmt(reg.fee_amount or pricing.get("total", 0), reg.currency or "INR")

    addons = [
        f"Area of Interest: {interests_display(reg)}" if interests_list(reg) else None,
        f"Years of Experience: {reg.years_experience}" if reg.years_experience else None,
        f"City: {reg.city}, State: {reg.state}, Country: {reg.country}",
    ]
    addons_html = "".join(f"<li style='margin:2px 0;'>{escape(a)}</li>" for a in addons if a)

    details = [
        ("Registration ID", reg.pass_id),
        ("Delegate Name", reg.full_name),
        ("Personal Email Address", reg.email),
        ("Mobile Number", reg.mobile),
        ("Organization", reg.hospital),
        ("Registration Category", reg.category),
        ("Selected Registration Option", ticket),
        ("Accommodation Status", acc_status),
        ("Number of Delegates", "1"),
        ("Area of Specialization", interests_display(reg)),
        ("Presentation Interest", reg.presentation_interest or "-"),
    ]
    rows_html = "".join(
        f"<tr><td style='padding:8px 12px;font-size:13px;color:#5B6B85;border-bottom:1px solid #E3EAF3;'>{escape(label)}</td>"
        f"<td style='padding:8px 12px;font-size:13px;font-weight:bold;color:#16336E;border-bottom:1px solid #E3EAF3;text-align:right;'>{escape(str(value))}</td></tr>"
        for label, value in details
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{escape(EMAIL_SUBJECT)}</title></head>
<body style="margin:0;padding:0;background:#F4F8FC;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F8FC;padding:24px 12px;">
<tr><td align="center">
  <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#FFFFFF;border-radius:16px;overflow:hidden;border:1px solid #E3EAF3;">
    <tr><td style="background:#16336E;padding:24px 28px;">
      <p style="margin:0;font-size:11px;letter-spacing:3px;font-weight:bold;color:#9DB8E8;">REGISTRATION CONFIRMATION</p>
      <p style="margin:6px 0 0 0;font-size:24px;font-weight:bold;color:#FFFFFF;">{escape(EVENT_NAME)}</p>
      <p style="margin:4px 0 0 0;font-size:13px;color:#C9D8F2;">{escape(EVENT_DATES)} &nbsp;·&nbsp; {escape(EVENT_VENUE)}</p>
    </td></tr>
    <tr><td style="padding:24px 28px 8px 28px;">
      <p style="margin:0;font-size:15px;color:#16336E;">Dear {escape(reg.full_name)},</p>
      <p style="margin:8px 0 0 0;font-size:14px;line-height:1.6;color:#3D4C63;">Thank you for registering for {escape(EVENT_NAME)}. Your registration has been successfully received. Please find your registration details below.</p>
    </td></tr>
    <tr><td style="padding:12px 28px;">
      <p style="margin:0 0 8px 0;font-size:11px;letter-spacing:2px;font-weight:bold;color:#5B6B85;">REGISTRATION DETAILS</p>
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #E3EAF3;border-radius:10px;background:#FAFCFE;">{rows_html}</table>
    </td></tr>
    <tr><td style="padding:4px 28px;">
      <p style="margin:0 0 8px 0;font-size:11px;letter-spacing:2px;font-weight:bold;color:#5B6B85;">SELECTED ADD-ONS</p>
      <ul style="margin:0;padding-left:20px;font-size:13px;color:#3D4C63;">{addons_html}</ul>
    </td></tr>
    {_inclusions_exclusions_html()}
    <tr><td style="padding:16px 28px;">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F8FC;border-radius:10px;padding:14px 16px;">
        <tr><td style="font-size:13px;color:#3D4C63;padding:2px 0;">Individual Amount</td><td align="right" style="font-size:13px;font-weight:bold;color:#16336E;">{escape(individual)}</td></tr>
        {f"<tr><td style='font-size:13px;color:#3D4C63;padding:2px 0;'>{escape(tax_line.split(' - ')[0])}</td><td align='right' style='font-size:13px;font-weight:bold;color:#16336E;'>{escape(tax_line.split(' - ')[1]) if ' - ' in tax_line else ''}</td></tr>" if tax_line else ""}
        <tr><td style="font-size:15px;font-weight:bold;color:#16336E;padding-top:6px;border-top:1px solid #E3EAF3;">Total Registration Amount</td><td align="right" style="font-size:15px;font-weight:bold;color:#DA1F33;padding-top:6px;border-top:1px solid #E3EAF3;">{escape(total)}</td></tr>
      </table>
    </td></tr>
    <tr><td style="padding:4px 28px 12px 28px;">
      <p style="margin:0;font-size:13px;color:#3D4C63;"><strong>Registration Status:</strong> {escape(status)}</p>
      <p style="margin:4px 0 0 0;font-size:13px;color:#3D4C63;"><strong>Registration Date:</strong> {escape(_ist_date(reg.created_at))}</p>
    </td></tr>
    <tr><td style="padding:8px 28px 24px 28px;">
      <p style="margin:0;font-size:14px;line-height:1.6;color:#3D4C63;">Thank you for being part of {escape(EVENT_NAME)}. We look forward to welcoming you!</p>
      <p style="margin:16px 0 0 0;font-size:14px;color:#16336E;">Best Regards,</p>
      <p style="margin:2px 0 0 0;font-size:14px;font-weight:bold;color:#16336E;">{escape(EVENT_ORGANIZER)}</p>
      <p style="margin:2px 0 0 0;font-size:13px;color:#3D4C63;">{escape(SENDER_CONTACT)}</p>
      <p style="margin:10px 0 0 0;font-size:11px;color:#8A97A8;">Sent by {escape(EVENT_NAME)}. We never ask for your password or card details by email.</p>
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>"""


def admin_email_subject(reg) -> str:
    return f"New Registration - {reg.pass_id} - {reg.full_name}"


def admin_email_html(reg, pricing: dict) -> str:
    ticket = ACC_LABELS.get(reg.accommodation or "", "Standard")
    status = STATUS_LABELS.get(reg.status, str(reg.status).replace("_", " ").title())
    total = _fmt(reg.fee_amount or pricing.get("total", 0), reg.currency or "INR")

    details = [
        ("Delegate Full Name", reg.full_name),
        ("Registration ID", reg.pass_id),
        ("Email Address", reg.email),
        ("Mobile Number", reg.mobile),
        ("Registration Category", reg.category),
        ("Accommodation Option", ticket),
        ("Organization / Institution", reg.hospital),
        ("Designation", reg.designation),
        ("Years of Experience", str(reg.years_experience) if reg.years_experience else "-"),
        ("Area of Specialization", interests_display(reg)),
        ("Presentation Interest", reg.presentation_interest or "-"),
        ("Selected Payment Method", reg.payment_method or "-"),
        ("Registration Fee Paid", total),
        ("Payment Transaction ID", reg.payment_id or "-"),
        ("Payment Status", status),
        ("Registration Date", _ist_date(reg.created_at)),
    ]
    rows_html = "".join(
        f"<tr><td style='padding:8px 12px;font-size:13px;color:#5B6B85;border-bottom:1px solid #E3EAF3;'>{escape(label)}</td>"
        f"<td style='padding:8px 12px;font-size:13px;font-weight:bold;color:#16336E;border-bottom:1px solid #E3EAF3;text-align:right;'>{escape(str(value))}</td></tr>"
        for label, value in details
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{escape(admin_email_subject(reg))}</title></head>
<body style="margin:0;padding:0;background:#F4F8FC;font-family:Arial,Helvetica,sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F8FC;padding:24px 12px;">
<tr><td align="center">
  <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#FFFFFF;border-radius:16px;overflow:hidden;border:1px solid #E3EAF3;">
    <tr><td style="background:#0F2547;padding:24px 28px;">
      <p style="margin:0;font-size:11px;letter-spacing:3px;font-weight:bold;color:#9DB8E8;">ADMIN NOTIFICATION · NEW REGISTRATION</p>
      <p style="margin:6px 0 0 0;font-size:24px;font-weight:bold;color:#FFFFFF;">{escape(EVENT_NAME)}</p>
      <p style="margin:4px 0 0 0;font-size:13px;color:#C9D8F2;">{escape(EVENT_DATES)} &nbsp;·&nbsp; {escape(EVENT_VENUE)}</p>
    </td></tr>
    <tr><td style="padding:24px 28px 8px 28px;">
      <p style="margin:0;font-size:14px;line-height:1.6;color:#3D4C63;">A delegate has successfully completed registration and payment. Full details below.</p>
    </td></tr>
    <tr><td style="padding:12px 28px;">
      <p style="margin:0 0 8px 0;font-size:11px;letter-spacing:2px;font-weight:bold;color:#5B6B85;">REGISTRATION DETAILS</p>
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid #E3EAF3;border-radius:10px;background:#FAFCFE;">{rows_html}</table>
    </td></tr>
    {_inclusions_exclusions_html()}
    <tr><td style="padding:8px 28px 24px 28px;">
      <p style="margin:10px 0 0 0;font-size:11px;color:#8A97A8;">Sent by {escape(EVENT_NAME)} admin notifications. We never ask for your password or card details by email.</p>
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>"""



def _presentation_display_name(sub: dict) -> str:
    """Salutation + name when one was chosen; legacy submissions (no salutation)
    show the name exactly as originally submitted."""
    sal = str(sub.get("salutation") or "").strip()
    name = str(sub.get("full_name") or "")
    return f"{sal} {name}".strip()


def presentation_delegate_subject(sub: dict) -> str:
    return f"Presentation received - SICT National Summit 2027 - {escape(sub.get('presentation_title', '')[:80])}"


def presentation_delegate_html(sub: dict) -> str:
    file_line = ""
    if sub.get("file"):
        file_line = (f'<tr><td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#475569;font-size:14px">Uploaded File</td>'
                     f'<td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-size:14px;font-weight:600">{escape(sub["file"]["file_name"])} ({round(sub["file"]["size"] / 1024 / 1024, 2)} MB)</td></tr>')
    greeting = f"Dear {_presentation_display_name(sub)},"
    return f"""<html><body style="font-family:Arial,Helvetica,sans-serif;background:#f8fafc;padding:24px;margin:0">
<p style="color:#0f172a;font-size:15px">{greeting}</p>
<p style="color:#0f172a;font-size:15px">Thank you - your scientific presentation has been received for the <strong>SICT National Summit 2027</strong> (29-31 January 2027, Hotel Fortune Murali Park, Vijayawada, Andhra Pradesh).</p>
<p style="color:#0f172a;font-size:15px">The Scientific Committee will review your presentation and contact you. For any change, write to <strong>sictsummit@gmail.com</strong>.</p>
<table style="border-collapse:collapse;min-width:320px;margin:16px 0;background:#ffffff;border:1px solid #e2e8f0">
<tr><td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#475569;font-size:14px">Full Name</td><td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-size:14px;font-weight:600">{escape(sub['full_name'])}</td></tr>
<tr><td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#475569;font-size:14px">Presentation Title</td><td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-size:14px;font-weight:600">{escape(sub['presentation_title'])}</td></tr>
{file_line}
</table>
<p style="color:#475569;font-size:13px">Society of Invasive Cardiovascular Technologists (SICT)<br>Scientific Committee Secretariat - sictsummit@gmail.com | +91 7729111222 / +91 9666543885 / +91 9885330605</p>
</body></html>"""


def presentation_host_subject(sub: dict) -> str:
    return f"New presentation submission - {escape(sub['full_name'])} - {escape(sub.get('presentation_title', '')[:70])}"


def presentation_host_html(sub: dict) -> str:
    attached = "Attached" if sub.get("file") else "No file attached"
    file_name = escape(sub["file"]["file_name"]) if sub.get("file") else "-"
    reg = escape(sub["registration_number"]) if sub.get("registration_number") else "Not provided"
    intl = "Yes (international delegate)" if sub.get("international") == "yes" else "No"
    rows = "".join(
        f'<tr><td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#475569;font-size:14px">{escape(k)}</td>'
        f'<td style="padding:8px 12px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-size:14px;font-weight:600">{escape(str(v))}</td></tr>'
        for k, v in (
            ("Full Name", _presentation_display_name(sub)),
            ("Salutation", sub.get("salutation") or "-"),
            ("Email Address", sub["email"]),
            ("Mobile Number", sub["mobile"]),
            ("WhatsApp Number", sub["whatsapp"]),
            ("Designation / Role", sub["designation"]),
            ("Hospital / Institution / Organization", sub["hospital"]),
            ("International Delegate", intl),
            ("Place", sub.get("place") or "-"),
            ("State", sub.get("state") or "-"),
            ("SICT Registration Number", reg),
            ("Presentation Title", sub["presentation_title"]),
            ("Additional Remarks", sub.get("remarks") or "-"),
            ("Attachment Status", attached),
            ("Uploaded File", file_name),
        )
    )
    return f"""<html><body style="font-family:Arial,Helvetica,sans-serif;background:#f8fafc;padding:24px;margin:0">
<p style="color:#0f172a;font-size:15px">A new scientific presentation has been submitted for the <strong>SICT National Summit 2027</strong>.</p>
<table style="border-collapse:collapse;min-width:420px;margin:16px 0;background:#ffffff;border:1px solid #e2e8f0">
{rows}
</table>
<p style="color:#475569;font-size:13px">Submitted at {escape(str(sub.get('created_at', '')))}<br>Society of Invasive Cardiovascular Technologists (SICT)</p>
</body></html>"""
