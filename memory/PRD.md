# PRD — SICT National Summit 2027 · Event Registration Page

## Original problem statement
Build a mobile-first event registration page using the attached poster (SICT National Summit 2027 — Society of Invasive Cardiovascular Technologists, Andhra Pradesh, India) as the visual reference. Same colour palette, typography style, graphic motifs, and overall mood. Clean single-page layout: hero, event details, registration form. Copy event facts, logos and contact details accurately from the poster; flag anything missing. Short form (full name, email, mobile). Paid event (₹1,000 confirmed by user): show exact fee before checkout, Razorpay checkout, confirm only after server-side payment verification, allow retries without duplicate registrations, show a registration reference on confirmation.

## User-confirmed decisions (ask_human)
- Registration: **Paid — ₹1,000** per delegate
- Timings shown as placeholder: **9 AM – 5 PM daily** (NOT printed on poster — flag for confirmation)
- Venue line: **"Vijayawada, Andhra Pradesh"** exactly as on poster (exact hall not printed — flag)
- Checkout: **Razorpay**

## Poster facts (source of truth)
- Event: SICT National Summit 2027; Organizer: Society of Invasive Cardiovascular Technologists (SICT), Andhra Pradesh, India
- Dates: Jan 29 – 31, 2027; Venue: Vijayawada, Andhra Pradesh
- Contacts: Mr Bala A R V +91 90595 00445 · Mr Trivendra +91 98856 46585 · Mr Pavan +91 77299 11222 · Mr Samuel +91 78290 09413
- Motifs recreated as original SVG: red heart swirl, cyan stent-mesh globe, ECG heartbeat line, red/blue wavy swooshes
- Original poster image shown beside hero (desktop) and below key details (mobile) via public asset URL

## Architecture
- FastAPI backend (`/app/backend/server.py`): `/api/event`, `POST /api/registrations`, `GET /api/registrations/{id}`, `POST .../checkout`, `POST .../verify` (HMAC-SHA256 signature verification), `POST .../test-pay` (server-authoritative, only when keys absent). MongoDB `registrations` collection (MONGO_URL/DB_NAME), email index; retry reuses the same registration (no duplicates); same email with confirmed status returns `already_confirmed`.
- React CRA frontend (`/app/frontend`): single page — Navbar, Hero (masked line-by-line reveal, countdown, poster frame with parallax), Marquee, Details bento + tap-to-call contacts, RegistrationForm + dual-mode checkout (real Razorpay script when `RAZORPAY_KEY_ID/SECRET` set; labeled TEST checkout modal otherwise), Confirmation delegate pass with pass ID `SICT27-XXXXXX`, print support. Lenis smooth scroll, framer-motion reveals, Barlow Condensed / Manrope / JetBrains Mono, custom favicon `sict-mark.svg`.

## Implemented (2026-11-30)
- Full page + backend, dual-mode payment flow, duplicate-safe registration, print pass, all data-testids from manifest
- Verified: curl end-to-end (create → checkout → fail → retry success → duplicate → validation) + desktop/mobile screenshots incl. full payment flow to delegate pass

## Update (2026-12-01) — rebrand + category-based payment (user revision)
- Logo: custom SVG mark replaced with the official SICT logo (cropped from the uploaded poster, proportions preserved) — navbar, footer, delegate pass, favicon (sict-favicon.png)
- Theme: dark navy → clean white; Inter typography; logo colours (navy/red/sky-blue) on buttons, links, accents; motifs recoloured
- Timings removed from every section (hero, details, form, /api/event, confirmation); date + venue kept
- Form: modal opened by every "Register Now"; 9 required fields in exact order (Full Name, Hospital/Institute, Designation, Category, City, State, Country, Email, Phone Number); Category dropdown placeholder "Select a category" with Cathlab Technology / Student / Industry Delegates; international phone support (8–15 digits, optional +)
- Category-based fees, server-side only: Cathlab Technology ₹1,000 · Student ₹1,000 · Industry Delegates ₹2,000; amount appears only inside the checkout; NO price anywhere on the site; retries reuse the same registration and always charge the latest saved category
- Verified 2026-12-01: curl per category (100000/100000/200000 paise, same record on category change, intl phone stored, fail→retry→confirm, duplicate guard, bad phone rejected) + desktop/mobile screenshot flows with in-page assertions (no ₹, no "9 AM", 9 fields, ₹1,000 vs ₹2,000 checkout, confirmation without prices)
- Note: a separate testing_agent tool is not available in this environment (tool_search found none) — verification performed end-to-end via API calls + browser automation

## Flags for the owner
- Exact venue (hall/hotel) not on poster — currently "Vijayawada, Andhra Pradesh"
- Razorpay keys: user skipped the secure card twice → checkout remains in labeled TEST MODE (simulated, no real money); add RAZORPAY_KEY_ID + RAZORPAY_KEY_SECRET to go live — nothing else changes, fees are already server-driven

## Backlog
- P0: Razorpay keys → live checkout (verify real order creation, test with ₹1 test order)
- P1: Email confirmation on successful registration (needs email provider)
- P2: Committee dashboard of registrations by category, sitemap + SEO meta per poster brand
