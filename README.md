# XVORTEX

Personal financial intelligence platform: loan management, market monitoring, paper trading
(simulated only, never real orders), analytics and an optional AI assistant.

**Status: version 1.0 (all 10 phases built).** Run `pytest -q` and `npm run build` on your own machine before you rely on it:
many API tests only run where FastAPI and SQLAlchemy are installed.

## Repository layout

```
backend/            FastAPI app, SQLAlchemy models, Alembic migrations, tests
  app/api/          routers (auth, admin, dashboard, settings, notifications), dependencies (session, CSRF, admin checks)
  app/core/         settings, Argon2 helpers, rate limiter, JSON logging
  app/models/       one module per domain
  app/services/     business logic (loan calculations, audit, admin bootstrap)
frontend/           React + TypeScript + Vite + Tailwind + Framer Motion
  src/components/   layout shell (sidebar, top bar) and UI pieces
  src/pages/        sign-in, users admin, module placeholders
backend/Dockerfile  Railway build for the API (runs migrations, then uvicorn)
frontend/Dockerfile Railway build for the frontend (Vite build served by Caddy, see frontend/Caddyfile)
.github/workflows/  CI
```

## Security model (phase 2)

- No public registration: an administrator creates accounts (Users page, or `ADMIN_EMAIL`/`ADMIN_PASSWORD` for the first one).
- Passwords: anyone can change their own from Account (needs the current password, is rate limited, and replaces every
  session including the current one, so a copied cookie stops working). An administrator can reset another user's
  password from the Users page (optionally generated in the browser); that signs the user out everywhere and lifts a
  sign-in lockout on the account. Both are audited. Admins cannot reset their own password that way.
- Locked out as the only administrator? From `backend/` with `DATABASE_URL` set to your Neon connection string, run
  `python -m app.cli reset-password you@example.com` (add `--activate` if the account was deactivated). It prompts for
  the new password, signs the account out everywhere and writes an audit row. It runs on your machine, not over HTTP.
- Passwords are hashed with Argon2id; minimum 12 characters.
- Login creates a server-side session. The browser only holds a random token in an `HttpOnly`, `Secure`
  (production), `SameSite=Lax` cookie; the database stores only its SHA-256 hash. Sessions expire after
  `SESSION_TTL_MINUTES` (default 12 hours).
- State-changing requests need the `X-CSRF-Token` header that matches the session.
- Login is rate limited per IP (20 attempts / 5 min) and per account (5 failures / 15 min). Each attempt is
  counted before the password is checked, so parallel requests cannot slip past the limit; a successful
  sign-in clears the account's count. The limiter is in memory, which is fine for one instance; use a
  shared store before scaling out. Trade-off: anyone who knows an email can lock that account for up to
  15 minutes by failing five times.
- Argon2 uses about 64 MiB per hash, and a small instance has little memory. `PASSWORD_HASH_CONCURRENCY` (default 2)
  caps how many hashes run at once; further logins wait their turn instead of exhausting memory.
- Client IPs (audit log, per-IP limit) come from `X-Forwarded-For`, but a hosting proxy appends to whatever the client
  sent, so only entries written by trusted proxies are believed: `TRUSTED_PROXY_HOPS` entries counted from the
  right (default 1). After the first deploy, sign in and check `select ip from audit_logs where action = 'login'
  order by id desc limit 1;` against your own public IP. If it shows a Railway or Cloudflare address, set
  `TRUSTED_PROXY_HOPS=2`. If the header is missing or malformed, the socket address is used.
- `ENVIRONMENT` must be `development` or `production`. It defaults to production, so a missing variable turns
  protections on (Secure cookie, API docs off) instead of off.
- Unknown email and wrong password return the same message and take similar time.
- Logins, failures, logouts and user changes are written to `audit_logs`.
- Every private route is attached via `PRIVATE` in `app/api/deps.py`; admin routes add `require_admin`.

## Local development

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env      # set DATABASE_URL, SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD
alembic upgrade head
uvicorn app.main:app --reload
pytest -q

# frontend (second terminal)
cd frontend
npm install
npm run dev                  # http://localhost:5173, /api is proxied to localhost:8000
```

Commit `frontend/package-lock.json` after the first `npm install`. CI and the frontend Dockerfile use `npm ci` once it exists
(and `npm install` until then). CI runs the backend tests, applies the Alembic migration to a real Postgres
(including `alembic check` against the models and a rollback), and type-checks and builds the frontend.

On Windows, `start-local.bat` in the project folder does the database step and starts both servers (after the
one-time backend setup and a filled-in `backend\.env`). Each line of `.env` must be `NAME=value` or a `#` comment.

## Deploy: GitHub, Neon, Railway

1. Push to a **private** GitHub repo. Never commit `.env`.
2. In Neon, create a project and copy the connection string (keep `sslmode=require`).
3. In Railway create a project and add two services with "Deploy from GitHub repo", both from this repo:

   | Service | Root Directory | Healthcheck Path | Variables |
   |---|---|---|---|
   | API | `/backend` | `/healthz` | `ENVIRONMENT=production`, `DATABASE_URL`, `SECRET_KEY`, `CORS_ORIGINS=https://xvortex.se`, `TRUSTED_PROXY_HOPS=1`, `PASSWORD_HASH_CONCURRENCY=2`, `ALPHAVANTAGE_DAILY_LIMIT=20`; optional `ALPHAVANTAGE_API_KEY`, `ANTHROPIC_API_KEY`; on an empty database also `ADMIN_EMAIL` and `ADMIN_PASSWORD` (12+ characters) |
   | App | `/frontend` | none | `VITE_API_URL=https://api.xvortex.se` |

   Each service builds from the `Dockerfile` in its folder. The API runs `alembic upgrade head` on every start.
   `VITE_API_URL` is baked into the frontend bundle at build time, so changing it needs a redeploy. There is no
   `railway.json`: Railway has deprecated Config as Code, so these settings live in the Railway dashboard.
4. After the first successful sign-in, **delete `ADMIN_PASSWORD`** from the API service's variables.
5. Check `https://<api-service>.up.railway.app/healthz` returns `{"status":"ok"}`.

### Custom domains (one.com DNS)

| Service | Custom domain | one.com record |
|---|---|---|
| App | `xvortex.se` (and `www.xvortex.se` if you want it served) | the records Railway lists for each domain |
| API | `api.xvortex.se` | the CNAME Railway lists for `api` |

Add each domain in the service's Settings > Networking, then create the records Railway lists at one.com. For the root
domain, delete any existing root (`@`) A/AAAA or parking records first, since a name can have only one set. Railway
issues HTTPS certificates after verification. If you use CAA records, they must allow the certificate authority
Railway uses. Custom domains need Railway's Hobby plan. Both hosts share `xvortex.se`, which is what lets the
session cookie work between the app and the API.

## Command Center (phase 3)

- `GET /api/dashboard/summary` is computed from the signed-in user's own rows on every request; there is no demo data.
- Loan totals are grouped by currency and never added across currencies. Outstanding principal and remaining
  interest come from the stored repayment schedule and recorded payments (oldest installment first, interest before principal).
- Paper trading shows cash, invested amount at cost and realized profit/loss. Market value and unrealized
  profit/loss are reported as unavailable until a price source exists (phase 5); they are never estimated.
- Payments beyond what a loan owes are shown as "Paid beyond schedule" instead of being dropped. Remaining
  interest follows the original schedule and is not recalculated after early repayments; the widget says so.
- Market watch and news show an explicit "not connected" note instead of placeholder quotes or headlines.
- Widget order and visibility are saved per user via `PUT /api/settings/dashboard-layout`.
- The bell in the top bar reads `GET /api/notifications` (each user sees only their own).

## Loans (phase 4)

- Borrowers and loans belong to one user. Every route filters by the signed-in user and answers 404 for anything
  that is not theirs; the database also refuses a loan whose borrower belongs to a different user (composite foreign
  key `fk_loans_borrower_same_user`) and checks frequency, method, status and currency.
- `POST /api/loans/preview` builds a schedule without saving. Creating a loan stores its schedule; it is not
  recomputed later, so changing code never rewrites an existing loan's dues.
- Payments are dated on or after the loan start and not in the future. Overpayment is accepted and shown as
  "paid beyond schedule". Deleting a payment is allowed and recalculates everything.
- Status: `active` becomes `repaid` automatically when every installment is paid, and returns to `active` if a
  payment is deleted. `closed` is set by hand and only changes by hand. Only repaid or closed loans can be archived,
  and a borrower with active loans cannot be archived.
- Risk is shown only for active, unarchived loans. Concentration compares a loan with the user's other open loans
  in the same currency.
- Not yet: editing the terms of a saved loan (create a new loan instead), recalculating interest after early
  repayment, and CSV export (phase 7).

## Market (phase 5)

- Prices come from Alpha Vantage as **end-of-day** closes (the free plan serves the latest 100 trading days). Nothing
  is live, and the page says so. Set `ALPHAVANTAGE_API_KEY` to turn prices on; without it watchlists still work and
  prices show as unavailable. Nothing is ever estimated.
- The free plan allows 25 requests a day and 5 a minute, so prices are saved in `market_data_cache`, shared by all
  users, and reused for `MARKET_CACHE_HOURS` (12). Every provider request is counted before it is made, against
  `ALPHAVANTAGE_DAILY_LIMIT` (20, per UTC day; the provider's own day may roll over at another time, so the
  default leaves headroom). When the budget is used up or the provider fails, the last saved prices are shown
  marked out of date.
- Listing watchlists never calls the provider. Loading a chart does, once per symbol per cache period, and only for
  symbols on one of your watchlists. "Refresh prices" is limited to once per 15 minutes per symbol.
- SMA(20), SMA(50) and Wilder RSI(14) are calculated here from the saved closes. They describe past prices and are
  not advice or predictions. A table view of the same numbers is one click away from the chart.
- Not yet: symbol search, intraday data, valuing paper positions (phase 6) and news.

## Paper trading (phase 6)

- Everything is simulated: orders, trades and positions carry `is_simulated`, enforced `TRUE` by the database, and
  no broker or exchange is ever contacted.
- Orders are **market orders** filled at the latest saved end-of-day close (Market phase), with no fees. The fill
  shows which trading day the price is from. Limit orders and fees are not built yet.
- The price comes from the shared saved prices; if they are missing the order fetches them within the daily request
  budget, and if that fails, or the latest close is more than 7 days old, the order is refused rather than
  filled at an invented price. Only symbols on one of your watchlists can be traded.
- Long only: no shorting, no margin. An order cannot spend more cash than the account has or sell more than it holds.
  Buying updates a volume-weighted average entry price; selling realizes profit against that average.
- Each account has one currency (migration 0003). Cash and prices are taken to be in it and nothing is converted,
  so choose the currency the symbols trade in. The Command Center adds up only accounts in your display currency
  and says how many were left out.
- Market value and unrealized profit/loss use saved closes only. If an open position has no saved price the account
  shows "needs prices" instead of a partial total.

## Analytics (phase 7)

- Reports are computed from your own rows on every request: loans by currency (totals, risk counts, a per-loan
  table), monthly cash flow, and paper accounts. Amounts in different currencies are never added together.
- Cash flow shows payments **received** per month for the past 12 months and what is **still owed** by due month for the
  next 12, on open loans. Installments already past due are reported as overdue rather than put in a past month, and
  anything later than the window is shown as a separate figure. It is a view of the schedule, not a forecast: it does not
  guess which payments will be late.
- CSV exports (loans, loan payments, one loan's schedule, paper positions) are built on the server for the signed-in
  user only. Text that starts with `=`, `+`, `-` or `@` (a borrower name, a note) is prefixed with an apostrophe so a
  spreadsheet cannot run it as a formula. Files carry a UTF-8 byte-order mark so Excel reads å, ä and ö correctly. Each
  export is written to the audit log.
- PDF: "Print or save as PDF" uses the browser's print dialog with a print layout (light colours, no navigation), so
  there is no PDF library on the server. Choose "Save as PDF" as the printer.
- Not yet: custom date ranges, charts for paper performance over time, and scheduled or emailed reports.

## Assistant (phase 8)

- Optional and off by default. Set `ANTHROPIC_API_KEY` in `backend/.env` to turn it on (usage is billed to your
  Anthropic account). `ASSISTANT_MODEL` (default `claude-sonnet-5-5`), `ASSISTANT_MAX_OUTPUT_TOKENS` (800) and
  `ASSISTANT_MESSAGES_PER_HOUR` (20 per user) are adjustable. Without a key nothing is ever sent anywhere.
- Your data is sent only for the categories ticked on each question: Loans, Paper trading, Market. The server builds
  the text itself from your own rows; the browser cannot supply data. "Show exactly what will be sent" displays that
  same text first.
- Never sent: borrower names, emails, phone numbers, notes, watchlist or account names, your email, passwords or
  tokens. Loans are labelled Loan A, Loan B; paper accounts are Account 1, 2; only ticker symbols and numbers are
  shared. Amounts stay in their own currency.
- Conversations are not stored. The browser holds the conversation and sends it with each question; the audit log
  records only that a question was asked, the categories, the model and token counts, never the text of the
  question or the answer.
- The model is told to treat your data as information, not instructions, not to give investment, tax or legal
  advice, not to predict prices or repayment, and to say what it was not given. It cannot act in the app. Replies are
  shown as plain text and are never rendered as HTML. Errors from the provider are never returned as 401, so a bad
  key cannot sign you out.
- The API request uses the Messages API with `anthropic-version: 2023-06-01`. If Anthropic changes the required
  version, `API_VERSION` in `backend/app/services/assistant/anthropic.py` is the one value to update.

## Backup

Account → **Download backup** saves one JSON file with everything you own: settings, borrowers, loans with their
schedules and payments, watchlists, and practice accounts with orders, positions and trades. Money is stored as text,
so nothing is rounded. Passwords, sessions, the audit log and the shared price cache are not included. Each download
is recorded in the audit log (counts only). The file holds loan details, so keep it somewhere private.

**Restore** (Account → Restore from a backup) reads such a file back. Rules:
- Into an empty account it just adds the data. If the account already has data it refuses, unless you tick
  "Replace my current data", which deletes the current data first.
- All or nothing: one transaction, so a file with any problem changes nothing, including the replace.
- The file is untrusted input. Every row gets a new id and the signed-in user as owner whatever the file claims; only
  known fields are read and type-checked; a row pointing at something missing from the file is rejected.
- Settings are not restored (quick to set again, and a file must not be able to switch on data sharing).
- Each restore is recorded in the audit log (counts only), and limited to 20 per hour.
Neon keeps only a short window of history on the free plan, so download a backup after any larger change.

## Security review (phase 9)

Checked by tests that cover every route automatically (`backend/tests/test_security.py`):
- Every `/api` route except sign-in rejects a visitor with no session (401). A new endpoint added without `PRIVATE`
  fails this test.
- Every state-changing route rejects a signed-in request that has no CSRF header, or a wrong one (403).
- Admin routes refuse regular users (403). Responses carry no password hashes.
- The API sends `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, HSTS in production,
  `Cache-Control: no-store` on `/api`, and a CSP of `default-src 'none'` (it returns only JSON and CSV).
- The static site sends the same headers plus a Content-Security-Policy in **Report-Only** mode (see the checklist
  below to enforce it). CI scans Python and npm dependencies for known vulnerabilities (shown, not blocking), and
  Dependabot opens weekly update pull requests.

Temporary passwords: when an administrator creates an account or resets a password, that password is temporary.
The person can sign in, but the server refuses every request except "who am I", change password and sign out (403,
"You must choose a new password...") until they choose their own, and the app sends them straight to Account. Signing in
again does not clear it; only a successful password change does. Resetting your own password from your machine with
`python -m app.cli reset-password` is not treated as temporary, since you chose it yourself.

Two-factor sign-in (optional, per person): Account → Two-factor sign-in. The app shows a key to add to any authenticator
app (Google Authenticator, Microsoft Authenticator, 1Password and so on) and turns on once you type a code from it, then
shows 8 one-time recovery codes, once. After that, signing in asks for the password and then a code. Rules:
- Codes are standard 6-digit, 30-second TOTP (RFC 6238, checked against its test vectors). A code works once; the one
  before and after the current 30 seconds are accepted to allow for clock drift.
- Wrong codes count against the same sign-in limits as wrong passwords. A wrong password never reveals whether
  two-factor is on.
- Turning it off needs your password and a current code (or recovery code), so a stolen session alone cannot remove it.
- Lost your phone and your recovery codes? From your machine: `python -m app.cli disable-2fa you@example.com`, then set it
  up again on Account. If it is the only administrator, that is the way back in.
- There is no QR code (that needs an extra library); type the key in, or use the "open it directly" link on a phone.

Known limits, deliberately left as they are:
- Login and password-change limits live in memory, which is correct for one instance. Use a shared store before
  running more than one.
- Anyone who knows an email can lock that account for up to 15 minutes by failing sign-in five times.
- Two-factor secrets are stored in the database as plain text (like most authenticator-app setups: the server needs them
  to check codes). Anyone who can read your database can read them, but they would also hold the password hashes.
  Neon's access controls and keeping `DATABASE_URL` private are what protect both.
- `package-lock.json` and a pinned Python lock file are not in the repository; generate and commit them
  (`npm install`, and `pip freeze` into a constraints file if you want exact pins).

Fonts (Sora and JetBrains Mono) are bundled into the app from the `@fontsource-variable` npm packages, so the app loads
nothing from Google or any other outside site.

## Release checklist (phase 10)

Before the first real use:
1. On your machine: `pip install -r requirements-dev.txt` then `pytest -q`. Nothing should be skipped. `npm run build`
   must pass. Commit `frontend/package-lock.json`.
2. Push; wait for the CI run to go green (tests, migrations on a real Postgres, build).
3. Deploy to Railway (see Deploy). Set `DATABASE_URL`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`; optionally
   `ALPHAVANTAGE_API_KEY` and `ANTHROPIC_API_KEY`. After the first sign-in, delete `ADMIN_PASSWORD`.
4. Check `/healthz`, `/readyz`, and sign in. Then run the `TRUSTED_PROXY_HOPS` check from the Security model section.
5. Enforce the CSP: open the site, visit every page with the browser console open, and look for messages starting with
   "Content-Security-Policy". If there are none, rename `Content-Security-Policy-Report-Only` to
   `Content-Security-Policy` in `frontend/Caddyfile` and redeploy. If there are some, they name what to allow.
6. Create the other users on the Users page. Give each a long password and ask them to change it on Account.
7. Backups: Neon keeps a restore window of recent history (its length depends on your plan). Find it in the Neon
   console, and try restoring to a new branch once so you know it works before you need it.

Running it:
- Locked out as administrator: `python -m app.cli reset-password you@example.com` (see Security model).
- On Railway's Free plan, idle services sleep and the first request afterwards is slow. Custom domains need Hobby.
- Rotating `SECRET_KEY` signs everyone out.
- The audit log (`audit_logs`) records sign-ins, user changes, loan and paper-trading changes, exports and assistant
  use (counts only, never the text). Read it with the Neon SQL editor.

## Design notes

- Money, prices and quantities are `NUMERIC`/`Decimal`, never floats.
- Paper-trading rows carry `is_simulated`, enforced `TRUE` by a database check constraint.
- Loan rules are documented in `backend/app/services/loans/amortization.py`; risk flags are rule-based, not
  predictions. A final period shorter than a full one pays prorated interest, and a schedule is capped at
  1200 installments. Installments less than a week late are not flagged, and the concentration flag needs at
  least three loans.
- Theme (dark or light) is stored in the browser for now; per-user settings sync arrives with the settings API.

## Roadmap

1 Architecture and database · 2 Auth and design system · 3 Command Center · 4 Loans · 5 Market · 6 Paper trading ·
7 Analytics · 8 Assistant · 9 Security and tests · **10 Final deploy (this commit)**
