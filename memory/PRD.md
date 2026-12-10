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

## Update (2026-12-01) — venue & directions (user revision 2)
- Venue confirmed by owner: "Fortune Murali Park, Vijayawada" (+ address: Sidhartha Nagar, Labbipet, Vijayawada, Andhra Pradesh 520010) — set across hero, marquee, details, registration modal header, confirmation, footer, and /api/event
- "Get Directions" buttons (Google Maps link from owner, opens new tab) beside the venue in hero + details; venue photo and Fortune Murali Park logo (both uploaded by owner, served from public asset URLs) shown in the details venue card
- Verified: both buttons' popups resolve to the maps/dir URL for Fortune Murali Park on desktop + mobile; images load; 44px tap target on mobile; no layout overflow

## Update (2026-12-01) — summit content + state/country dropdowns (user revision 3)
- Details section blank space filled: "What's inside the summit" highlights (live demos, faculty sessions, hands-on workshops, networking) in the dates card + "One summit, three communities" audience cards (Students / Cath Lab Technologists / Industry Delegates) with a "Register as …" button that opens the form with that category preselected
- Form: State is now a dropdown (36 Indian states/UTs + Other), Country a dropdown (India first + 20 countries + Other); both required; backend accepts any of them (verified: state Other + country United States accepted)
- Fixed: modal now remounts per open so category preselection applies; verified on desktop (Industry Delegates preselected → ₹2,000 flow) and mobile (Student preselected)
- Re-registered same email → straight to existing delegate pass (duplicate guard working end-to-end in UI)

## Update (2026-12-02) — new categories, fees, experience & interest fields (user revision 4)
- Form title now "Registration"; 11 fields in exact order: Full Name, Hospital/Institute, Designation, Category, Years of Experience (whole numbers ≥ 0), Area of Interest (6 options: Coronary Interventions, Cardiac Electrophysiology, Imaging, Structural Heart Interventions, Peripheral and Neurovascular Interventions, Calcium Modifications), City, State, Country, Email, Phone
- Categories replaced: Cardiovascular Technologist / Student-Cardiovascular Technology / Industry Partner / Spouse / International Delegate
- Server-side pricing (FEE_RULES, GST_RATE env-configurable, provisional 18%): CVT With Accommodation ₹8,000+GST=₹9,440 · CVT Without ₹5,000+GST=₹5,900 · Spouse ₹8,000+GST=₹9,440 · Student-CT ₹2,000+GST=₹2,360; accommodation labels only on the form, amounts only in the checkout breakdown (subtotal / GST / total); USD 200 for International Delegate
- Checkout deliberately DISABLED: International Delegate (USD merchant support unverified), Industry Partner (fee/accommodation unconfirmed) — reason shown on the form, button disabled, server blocks checkout too
- Accommodation choice provisionally mapped to Cardiovascular Technologist (ACCOMMODATION_ELIGIBLE config); selection cleared automatically when the category changes; amount+currency stored on the registration and verified server-side before confirming; retries stay on the same record
- Verified: full curl matrix (all combos, clearing rule, negative experience rejected, fail→retry→confirm) + desktop/mobile screenshots (GST breakdown rows, disabled notes, exact field order, no prices outside checkout)

## Update (2026-12-03) — accommodation for all non-students, confirmed totals, Pay Now button (user revision 5)
- Accommodation field now shows for every category EXCEPT Student-Cardiovascular Technology (hidden for students); required, both options unselected by default; cleared whenever the category changes
- Organizer-confirmed totals (18% GST/IGST confirmed): CVT with ₹9,440 / without ₹5,900 · Spouse with ₹9,440 (₹8,000) / without ₹5,900 (₹5,000) · Student-CT ₹2,360 · International Delegate with USD 236 (200+18% IGST) / without USD 177 (150+IGST) · Industry Partner both options unpriced
- Pay Now button shows the tax-inclusive total once the form is valid and the combination is priced (e.g. "Pay Now ₹9,440", "Pay Now USD 236"), updating instantly on category/accommodation change; fees appear ONLY on this button and inside the checkout (breakdown shows base, GST/IGST once, total)
- Combos without a confirmed total: payment disabled with "Online payment is not available for this selection yet." (Industry Partner both options); International Delegate checkout disabled pending USD merchant verification (USD-specific reason shown)
- Server: amount+currency computed from final selection, tax applied once, stored on the registration and re-verified at payment verification; retries stay on the same record
- Verified: curl matrix (all 9 priced combos + disabled combos + clearing rule + fail→retry→confirm) and desktop/mobile UI (student flow hides accommodation and shows Pay Now ₹2,360; CVT Without shows Pay Now ₹5,900 with identical checkout; category change resets radios + total; both disabled notes correct). No testing_agent tool exists in this environment — verified end-to-end via API + browser automation

## Update (2026-12-04) — venue photo replaced (user revision 6)
- Venue card photo swapped to the newly uploaded daytime hotel photo (served from public asset URL 6a98462d); loads on desktop + mobile, no layout overflow

## Update (2026-12-04) — payment-methods page + full confirmation (user revision 7)
- New full-page Payment step after the form: registration summary (delegate, category, accommodation, event, registration ID) with amount breakdown (subtotal / GST / total), 5 payment-method options (UPI with Google Pay · PhonePe · Paytm sub-labels, Debit Card, Credit Card, Net Banking, Other Methods), "Proceed to Pay ₹X" button
- Payment status messages: pending (spinner, "do not close"), failure/declined alert + "Retry payment — same registration", dismissed note ("payment not completed — saved, resume"), success → redirect to confirmation
- Confirmation page rebuilt: "Registration Successful!" headline, green "Payment Successful" chip, highlighted Registration ID; rows for all 13 fields (name, email, mobile, organization, designation, city+state, category, delegate type = accommodation label/Standard, registration fee from actual payment, payment method, transaction ID, registration ID, registration date in IST)
- Download Confirmation (PDF via jspdf, branded) + Print Confirmation buttons; all data dynamic from the registration + payment response — no dummy data
- Server: payment_method stored (gateway method fetched at verification for Razorpay; UI-selected method label in test mode); duplicate payments idempotent (confirmed record returns same txn); duplicate registrations blocked
- Verified: curl (create → checkout ₹9,440 → failure → retry success with method UPI → idempotent re-pay → duplicate-registration block) + desktop/mobile screenshots through the full register → pay → confirm flow incl. failure + retry with Net Banking. No testing_agent tool exists in this environment — verified via API + browser automation

## Update (2026-12-04) — backfill missing details on re-registration (user revision 8)
- Issue: registrations created before the full-form update (name/email/mobile only) confirmed as paid but showed "—" on the confirmation for hospital, designation, city/state, category, fee, method
- Fix: when a delegate with an existing confirmed record submits the full Registration form, all missing details are filled into the same record (never overwriting existing values), accommodation is set per the chosen category, the fee is backfilled from current category pricing when the record had none, and legacy test payments get "Test Payment" as the method — the delegate skips straight to their confirmation (no double payment)
- The payment-method step heading is now "Choose a payment method"
- Verified: simulated legacy record (3 fields only, confirmed, no fee) → form re-submission → confirmation shows every field filled (0 blanks), fee ₹9,440 backfilled, on desktop + mobile; API re-verified already_confirmed flag

## Update (2026-12-04) — payment-methods checklist re-verified end-to-end (user revision 9)
- Re-checked every requirement: Register Now → payment page, all 5 methods (UPI incl. GPay/PhonePe/Paytm, Debit, Credit, Net Banking, Other), amount shown before payment with subtotal+GST breakdown, method selection, Proceed to Pay button, pending/failed/dismissed/success messages — all working
- curl re-verified: checkout ₹5,900 INR → pay success with Net Banking persisted → duplicate payment idempotent (method unchanged)
- Razorpay keys: secure card skipped again (7th) → real gateway checkout still blocked; code is ready and auto-activates when RAZORPAY_KEY_ID + RAZORPAY_KEY_SECRET are saved

## Update (2026-12-07) — student options, experience removal, ₹5,900 root-cause fix (user revision 10)
- Student category now shows accommodation options like every other category: "With Accommodation" ₹5,900 (₹5,000 + 18% GST — derived from the site-wide pattern of a flat ₹3,000 stay component; organizer to confirm) and "Student – Without Accommodation" ₹2,360 (₹2,000 + GST — organizer-confirmed)
- "Years of Experience" is completely hidden and not collected for Student registrations (sent as 0); it still appears and is required for all other categories (shouldUnregister added so hidden fields never block submit)
- ₹5,900-everywhere bug root cause: re-submitting the form with an email that already had a CONFIRMED registration silently returned the old paid record — showing its old amount and "Payment Successful" regardless of the newly selected category — and even relabeled its accommodation without updating the fee (this corrupted layapolavarapu121@gmail.com to with+₹5,900; DB repaired to the truthful without-accommodation)
- Fix: different category/accommodation on a paid email returns different_selection=true → UI shows an amber duplicate notice (existing Registration ID, category, paid amount) and never opens the payment page; the paid record is never modified; same-selection re-submission still shows the pass (view-pass); legacy records with retired category names are renewed + fee backfilled only when the record has none
- Amount flow remains fully server-calculated: /api/event pricing → Pay Now label → create_checkout order/breakdown → gateway amount are all the same computed value per category+accommodation; no hardcoded amounts
- Testing: main-agent curl matrix (all 6 enabled combos, disabled combos, duplicate flags, laya consistency) + browser checks (student form desktop/mobile, duplicate notice, mobile payment ₹2,360) + testing_agent full regression: 12/12 backend pytest + 6/6 frontend flows passed, 0 issues (report /app/test_reports/iteration_1.json, suite /app/backend/tests/test_sict_registration.py)

## Update (2026-12-07) — Supabase database + Resend confirmation emails (user revision 11)
- Supabase Postgres integration: table `registrations` (32 columns — id, pass_id, full_name, email, mobile, hospital, designation, category, ticket_type, years_experience, area_of_interest, city, state, country, number_of_delegates, selected_options JSON, base_amount, tax_label, tax_rate, tax_amount, total_amount, currency, registration_status, payment_mode, payment_method, payment_reference, email_status, email_error, email_provider_id, email_sent_at, registration_date, updated_at) created via Alembic migration 0001_registrations; RLS enabled with no public policies (data reachable only through the secure backend); every registration is mirrored in real time (INSERT … ON CONFLICT DO UPDATE upsert keyed by id) — MongoDB stays the operational store powering the unchanged payment workflow
- Resend emails via Emergent managed proxy (no user key): responsive HTML confirmation email with all delegate details, ticket, pricing breakdown, status, IST date; fires automatically after each registration save; exactly-once via atomic Mongo claim (pending/failed → sending) with 5-minute stuck-claim recovery; failed sends logged with error + retried once when payment is confirmed; email status (pending/sending/sent/failed) tracked in Mongo and mirrored to Supabase
- UI additions (explicitly requested, nothing else touched): green success banner on the payment page ("Thank you! …" + email line + Registration ID) and a conditional "confirmation email sent to …" note on the confirmation page (only when email_status=sent)
- Env vars: DATABASE_URL (Supabase transaction pooler, secrets-injected), EMERGENT_EMAIL_KEY + EMAIL_FROM_NAME=SICT National Summit 2027 (backend .env)
- Testing-agent iteration 2 found a CRITICAL bug (session.merge() failing with duplicate-key on every Supabase UPDATE via the transaction pooler → rows never progressed past pending_payment) — fixed with a true PG upsert; plus stuck-claim recovery; all stale rows backfilled (149 mirrored, 67 confirmed = perfect Mongo↔Supabase consistency)
- Verified: full pytest 18/18 (12 pre-existing regression + 6 integration), live API e2e (delivered@resend.dev → email sent with provider id; example.com → failed with logged error, registration intact; duplicate → exactly-once; payment → mirrored confirmed), desktop+mobile browser (banner, conditional note, no overflow). Note: the email proxy rate-limits heavy bursts (429) — irrelevant for real delegate traffic; undeliverable test domains (example.com) are blocked by the proxy by design

## Update (2026-12-07) — student option removal, SCIT Summit email rebrand (user revision 12)
- Student category now offers ONLY "Without Accommodation" (₹2,000 + 18% GST = ₹2,360) — the With-Accommodation option was removed everywhere (form radios are now data-driven from server pricing previews, so students never see it); other categories unchanged (CVT/Spouse/International/Industry keep both options); Years of Experience stays hidden for students
- Confirmation email rebranded per spec: subject "SCIT Summit – Registration Confirmation", body/signature "SCIT Summit Organizing Team · scitsummit@gmail.com", field labels updated (Personal Email Address, Selected Registration Option, Accommodation Status, Selected Add-ons, Total Registration Amount), closing "Thank you for being part of SCIT Summit…"
- Verified: /api/event student pricing = single without entry; student e2e (register → checkout ₹2,360 → pay → Supabase row ticket_type "Without Accommodation", 200000/36000/236000, confirmed, UPI); email failure handling re-verified under proxy 429 rate limit (registration retained, error logged, retry fired at payment); pytest 17/17 (stale student-with expectations updated); desktop+mobile UI (single student radio, CVT both radios, Pay Now amounts correct, no overflow)
- SENDER PENDING DECISION: organizer requested sender scitsummit@gmail.com — not possible through Resend (Resend requires DNS-verifying a domain you own; gmail.com cannot be verified by anyone). Options presented: (a) managed sender + Reply-To scitsummit@gmail.com [recommended], (b) Gmail SMTP with app password (only way to literally send from the Gmail address, leaves Resend), (c) own Resend account + verified custom domain. Nothing changed until approval — current managed sender untouched

## Update (2026-12-07) — email system fix: admin notifications + payment-triggered confirmations (user revision 13)
- Reported bug "delegates not receiving confirmation emails" ROOT CAUSE (confirmed by Resend's own errors + testing agent): the configured from-address was a gmail.com address, which Resend can never verify → every send from the organizer's account was 403-rejected; additionally delegate emails previously fired at form submission rather than after payment
- NEW TRIGGER SEMANTICS (per organizer spec): NO emails at submission or while payment is pending/failed; on successful payment confirmation BOTH fire — delegate confirmation (to the delegate's address) and admin notification (to scitsummit@gmail.com owner inbox) — each exactly once via separate atomic claims (5-min stuck-claim recovery); repeated payments/resubmits never duplicate
- ADMIN NOTIFICATION (new): HTML email with all 14 fields (name, registration ID, email, mobile, category, accommodation option, organization, designation, years of experience, payment method, fee paid, transaction ID, payment status, IST date) to ADMIN_EMAIL via the organizer's own Resend account
- SENDER ROUTING (working today): delegate confirmations → Emergent-managed Resend integration (verified platform domain, delivers to any recipient) because a gmail.com from-address can't; admin notifications → organizer's own Resend account via onboarding@resend.dev → account owner inbox (sictsummit@gmail.com — note the account spells it SICT); once the organizer verifies a domain and updates RESEND_FROM_ADDRESS, delegate confirmations switch to that domain automatically (gmail.com addresses can never be used as Resend senders)
- DB: migration 0002_admin_email_columns (admin_email_status/error/provider_id/sent_at) + Supabase mirror of both statuses
- PaymentPage banner copy corrected ("will be sent once your payment is completed")
- VERIFIED (testing agent iteration 3, 100% pass): real delegate delivery (delivered@resend.dev, provider id), real admin delivery to the owner inbox (provider id), trigger matrix (nothing before payment / both after success / nothing on failed payment), exactly-once under repeat payments + resubmits, Supabase mirroring, 17/17 pytest; minor advisory notes (429 backoff, periodic claim sweep) deferred as future hardening

## Update (2026-12-07) — inclusions/exclusions, Others specialization, presentation popup (user revision 14)
- Registration page: two new panels inside the registration modal above the Pay Now button — "Registration Inclusions" (9 items, green check styling) and "Registration Exclusions" (5 items, red styling) — identical text to the email versions (constants paired across /app/frontend/src/constants/event.js and /app/backend/emailer.py)
- Both emails (delegate confirmation + admin notification) now include the same Inclusions/Exclusions panels plus the delegate's Registration ID, details and payment info
- Area of Interest gained "Others": selecting it reveals a mandatory "Please Specify Your Area of Specialization" text field (client-side + backend 422 validation), saved as area_other in Mongo + Supabase (migration 0003_area_other_presentation) and shown in both emails
- Presentation interest pop-up: the registration modal now opens on a mandatory step — "Are you interested in presenting at SICT Summit 2027?" with Yes/No options and a Continue gate (disabled until chosen); Yes saves "Interested", No saves "Not Interested" (presentation_interest in Mongo + Supabase), remembered (preselected) on reopen, included in the admin email and the delegate confirmation
- VERIFIED (testing agent iteration 4): 31/31 pytest (17 regression + 14 new), full browser flow desktop + mobile (popup both paths, Others field, panels content, no overflow), Supabase columns, fee matrix unchanged (CVT 944000/590000, Student 236000, Spouse same), duplicate/exactly-once email behavior intact — no defects found
- Note: email branding intentionally uses "SCIT Summit" spelling per the organizer's email spec (site brand remains "SICT National Summit 2027"); one-word change if they want alignment

## Update (2026-12-10) — case-presentation select, new categories, multi-interest checkboxes, student pricing (user revision 15)
- Case presentation: the Yes/No popup is REPLACED by a single-select field below Area of Interest — "Would you like to present a case at SICT Summit 2027?" with options Willing to Present / Need more details / Not at present (presentation_interest now stores these values; legacy "Interested"/"Not Interested" stay on old records and are rejected on new submissions); shown in the admin notification + delegate email
- Categories: Doctor, Nurse, Allied Healthcare Professionals, Others added (single-select dropdown, appended); selectable now, checkout disabled with "Online payment is not available for this selection yet." per category+accommodation combination until the organizer confirms prices (FEE_RULES _unpriced_options)
- Area of Interest: dropdown replaced by multi-select CHECKBOXES (all 7 options incl. Others); stored as a list in Mongo; Supabase column widened varchar(80)→text via migration 0004_area_interest_multi storing comma-joined values (legacy single-string rows remain valid — earlier selections preserved) and selected_options JSON keeps the list; emails display "Imaging, Others — Cardiac AI Research" (interests_display helper); empty selection → 422
- Student-Cardiovascular Technology: Accommodation field restored with BOTH options — Without ₹2,360 (₹2,000 + 18% GST) / With ₹9,440 (₹8,000 + 18% GST) — Pay Now label and the Razorpay order amount both come from the same server-calculated tax-inclusive total; accommodation selection + amount clear on category change (unchanged rule)
- Accommodation note: when With Accommodation is selected — "Hotel check-in is at 2:00 PM and check-out is at 12:00 PM (noon). For early check-out, please contact the event administrators." (data-testid accommodation-note)
- VERIFIED: pytest 48/48 (new multi-interest/legacy-coercion/presentation-validator/student-with-acc/new-categories tests added), curl matrix (amounts 236000/944000/590000, new categories checkout disabled, 422s), desktop+mobile browser flows (popup gone, checkboxes + Others specify, case-presentation select, note only on With, Pay Now labels, payment page subtotal+GST ₹5,900/₹2,360, no horizontal overflow) + testing agent iteration 5: 100% backend / 100% frontend, zero defects (/app/test_reports/iteration_5.json). Advisory notes only: on_event deprecation + RegistrationForm size — future hardening
- Note: Razorpay keys still pending — "charge the correct amount in Razorpay" is verified through the server-computed order path (order amount = tax-inclusive total) in test mode; real gateway activation happens automatically once keys are saved

## Update (2026-12-10) — new categories priced + sictians.com sender domain (user revision 16)
- Doctor, Nurse, Allied Healthcare Professionals, Others now use the confirmed standard pricing (same helper as CVT/Spouse): With ₹8,000 + 18% GST = ₹9,440 · Without ₹5,000 + 18% GST = ₹5,900; accommodation required, Pay Now label + Razorpay order both use the server-calculated tax-inclusive total, label/amount update on selection change. International Delegate (USD unverified) and Industry Partner (unpriced) stay disabled
- Razorpay: organizer deferred live keys — checkout stays in labeled TEST mode (auto-activates when keys are saved)
- Committee presentation list: SKIPPED per organizer; presentation_interest continues to save per registration (Willing to Present / Need more details / Not at present)
- SENDER DOMAIN (in progress): sictians.com added to the organizer's own Resend account via API (id 9ee4dd86-cdea-48cf-8ab3-f9b9ac4bb58e, status not_started); DNS records shown to the organizer — 1 TXT DKIM resend._domainkey p=MIGfMA0…AQAB · 2 MX send feedback-smtp.us-east-1.amazonses.com prio 10 · 3 TXT send v=spf1 include:amazonses.com ~all · 4 CNAME rsend send.forge.rmta.net (all TTL Auto). DELEGATE EMAILS STAY ON THE MANAGED PATH until Resend reports the domain verified; activation = update RESEND_FROM_ADDRESS (secrets card) to e.g. registrations@sictians.com — _gmail_blocked() then routes delegate emails through the own account automatically; setting it before verification would 403-reject delegate sends
- Once verified, admin notifications can also move from onboarding@resend.dev (owner-inbox-only) to registrations@sictians.com, enabling delivery to scitsummit@gmail.com (original spelling) — pending organizer confirmation of the admin inbox
- VERIFIED: pytest 52/52 (8 new category/pricing combos), curl (all four cats 944000/590000 enabled, Nurse-with e2e confirmed at 944000), browser (Allied: no disabled note, Pay Now ₹9,440↔₹5,900 updates, note only on With, payment page ₹5,900, no overflow)

## Flags for the owner
- EMAIL SENDER (ACTION NEEDED): own Resend account is wired (RESEND_API_KEY active, dual-path live); RESEND_FROM_ADDRESS still holds the gmail.com address → Resend rejects every send with 403 "The gmail.com domain is not verified" (registrations are never lost — they save fine, emails mark Failed with the error logged and retry at payment). To activate: Resend → Domains → Add your domain → add the DNS records → wait for Verified → then update RESEND_FROM_ADDRESS to an address on that domain (secure card) → I restart the backend and verify live delivery
- Razorpay keys still not provided → checkout remains in labeled TEST MODE
- International Delegate checkout disabled until USD is verified on the merchant Razorpay account
- Industry Partner: fee + accommodation rules unconfirmed → checkout disabled

## Backlog
- P0: Razorpay keys → live checkout (verify real order creation, test with ₹1 test order)
- P1: Email confirmation on successful registration (needs email provider)
- P2: Committee dashboard of registrations by category, sitemap + SEO meta per poster brand
