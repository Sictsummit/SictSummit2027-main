# Deploying SICT Summit 2027 to Netlify (https://www.sictians.com)

## What runs where

| Piece | Runs on | Notes |
|---|---|---|
| Frontend (React static build) | **Netlify** | built from `frontend/` |
| Backend API (FastAPI) | **Separate host — it cannot run on Netlify** | registration API, pricing, Razorpay order creation + signature verification, Supabase mirror, Resend emails, admin notifications |
| MongoDB (operational store) | With the backend host | reached via `MONGO_URL` |
| Supabase Postgres (mirror) | Supabase cloud | reached via `DATABASE_URL` |

The frontend talks to the backend through one environment variable:
`REACT_APP_BACKEND_URL` (e.g. `https://<backend-host>`) — the app calls
`REACT_APP_BACKEND_URL + /api/...` directly, so no Netlify proxy is needed.

## Netlify build settings (also encoded in netlify.toml)

- **Base directory:** `frontend`
- **Build command:** `yarn install && yarn build`
- **Publish directory:** `frontend/build` (shown in the Netlify UI)
- **Environment variables** (Site configuration → Environment variables):
  - `REACT_APP_BACKEND_URL` — the backend's public origin. **Set it before the
    first deploy** (Create React App bakes it into the bundle at build time).
- `NODE_VERSION=20` is pinned in `netlify.toml`.

## Import steps

1. Push the repo to GitHub (Emergent chat input → "Save to GitHub").
2. Netlify → **Add new site → Import an existing project → GitHub** → pick this repo.
3. Branch `main`. Netlify reads `netlify.toml` — confirm it shows base
   `frontend`, publish `frontend/build`, build `yarn install && yarn build`.
4. Add the `REACT_APP_BACKEND_URL` env var, then **Deploy**.
5. **Site configuration → Domain management → Add a domain** → `www.sictians.com`
   (primary). Add `sictians.com` too; keep `www` as primary and let the apex
   redirect to `https://www.sictians.com`.
6. When Netlify asks about DNS, choose **"No — I'll configure DNS myself"**
   (DNS stays at Hostinger).
7. Netlify then shows the DNS values for this deployment — enter them at
   Hostinger (next section).
8. HTTPS certificate issues automatically once DNS verifies; enable **Force HTTPS**.

## DNS records to enter at Hostinger (hPanel → Domains → sictians.com → DNS zone)

Use the exact values shown on Netlify's Domain management page for this site:

| Type | Host | Value | Notes |
|---|---|---|---|
| A | `@` | `75.2.60.5` | Netlify load balancer — confirm the value Netlify displays |
| CNAME | `www` | `<your-site>.netlify.app` | exact value Netlify shows, e.g. `sict-summit-2027.netlify.app` |

- Remove/replace Hostinger's default parking records (any existing `@` A/AAAA
  or conflicting CNAMEs).
- Keep TTL at the default (or 3600). Verification usually takes 5–30 minutes.
- SSL/TLS: keep Hostinger's zone DNS-only — the certificate is issued by Netlify.

## Backend deployment options

**Option A (recommended — zero migration):** keep the backend on the Emergent
platform deployment. Press Deploy in Emergent; the platform serves the FastAPI
app at a public URL with `/api` routes. Set `REACT_APP_BACKEND_URL` on Netlify
to that origin. MongoDB, Supabase, Resend and Razorpay configuration all stay
as they are, and existing registration data is preserved.

**Option B (self-host):** deploy `backend/` to Render/Railway/Fly with
`uvicorn server:app --host 0.0.0.0 --port $PORT` and migrate MongoDB to
MongoDB Atlas (`mongodump`/`mongorestore`). Required env vars there:
`MONGO_URL`, `DB_NAME`, `DATABASE_URL` (Supabase), email credentials —
`RESEND_API_KEY` + `RESEND_FROM_EMAIL` (a sender address on a domain verified
in your own Resend account; `ADMIN_EMAIL` receives the organizer notification).
`EMERGENT_EMAIL_KEY` is NOT required — the backend starts without it; without
it the optional managed email proxy is simply unavailable and any send that
would use it fails loudly (logged, email status marked failed). Also:
`RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `CORS_ORIGINS`,
`PUBLIC_PAYMENTS_BLOCKED_ORIGINS`, and optional `EMAIL_FROM_NAME`
(sender display name; defaults to "SCIT Summit Organizing Team").

After the backend URL is final, tighten `CORS_ORIGINS` from `*` to the exact
site origins (`https://www.sictians.com,https://sictians.com,<preview origin>`).

## Public payments gate ("Online payments will open soon")

- The backend env var `PUBLIC_PAYMENTS_BLOCKED_ORIGINS` lists the origins where
  payment-order creation is blocked — currently
  `https://www.sictians.com,https://sictians.com`.
- Visitors from those origins can browse the summit details, open the
  registration form and submit it, but the Pay Now button is replaced with
  "Online payments will open soon" and the API refuses checkout / payment
  verification for those origins (server-side enforcement, not just UI).
- The review/preview origin is **not** on the list, so Razorpay Test Mode
  checkout works there.
- When live checkout is ready: remove the origins from
  `PUBLIC_PAYMENTS_BLOCKED_ORIGINS` (or clear the variable) and restart the
  backend.

## Razorpay (Test Mode active)

- `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` are saved in the backend platform
  environment (test slots). The Key Secret never leaves the server — the browser
  receives only `key_id` + `order_id`, and every payment is verified server-side
  (order amount/currency match + HMAC signature) before a registration confirms.
- In the review environment: checkout creates a real Razorpay **test** order for
  the exact server-calculated tax-inclusive total (the same amount shown on the
  Pay Now button), opens the hosted Razorpay checkout (Test Mode), and a
  successful payment confirms the registration and triggers the delegate +
  admin emails. A failed/abandoned payment leaves the registration
  `pending_payment` and retryable, with no emails sent.
- The method actually used (UPI / Card / Net Banking / Wallet / EMI) is fetched
  from the payment object and stored with the registration.
- Test transactions stay separate from public traffic: the public site cannot
  create orders at all (see the gate below), so no public delegate can mix
  test payments into real registrations. Preview/review registrations are
  clearly marked `payment_mode` and use test orders.
- When live checkout is ready: keep the keys' live slots, remove the origins
  from `PUBLIC_PAYMENTS_BLOCKED_ORIGINS`, and publish.

## Razorpay merchant-review URLs (once the site is live)

| Page | URL |
|---|---|
| Summit details / About | `https://www.sictians.com/#details` |
| Contact | `https://www.sictians.com/#contact` |
| Registration & pricing details | `https://www.sictians.com/#register` |
| Terms and Conditions | `https://www.sictians.com/terms` |
| Privacy Policy | `https://www.sictians.com/privacy` |
| Cancellation / Refund Policy | `https://www.sictians.com/cancellation-refund` |

`/terms`, `/privacy` and `/cancellation-refund` are structured placeholders —
the policy content must be supplied by the organizer (flagged in the pages).
