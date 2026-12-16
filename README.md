# Caspian Horizon Bank - Credit Risk Intelligence

Full-stack credit risk platform. Applications are checked in bulk instead of by hand, and Generative AI
explains every decision in plain English. Includes login (FIN + password), roles, an admin panel and an audit log.

```
caspian-horizon-bank/
├── backend/            FastAPI, scikit-learn, SQLite (dev) / PostgreSQL (production), Claude (GenAI layer)
│   └── app/            main.py, auth.py, db.py, banks.py, rules.py, model.py, ai.py
├── frontend-react/     React + TypeScript + Vite UI (login, dashboard, admin panel)
├── tests/              pytest API tests (auth, roles, lockout, audit, assessment, banks, requests, DB migration)
├── Dockerfile  docker-compose.yml  Caddyfile  .env.example  deploy/   (server deployment, backups)
└── README.md
```

## How a decision is made
1. **Policy rules** (`rules.py`) - 8 deterministic rules. Any failure = DECLINED.
2. **ML model** (`model.py`) - Gradient Boosting estimates probability of default (PD).
   PD < 15% approve, 15-35% manual review, >= 35% decline.
3. **Generative AI** (`ai.py`) - Claude explains each decision and summarizes batches. It never approves,
   declines, or changes a score. Without `ANTHROPIC_API_KEY` a template text is shown and the UI says so.

The ML model is trained on **synthetic data** generated at startup. This is a demo, not a production scorecard.
The 300-850 score range and the 550 minimum are demo assumptions, not the Azerbaijan Credit Bureau's scale.

## Bank offers (Azerbaijan)
Page **Bank offers** compares consumer-loan products of banks operating in Azerbaijan and lets a customer record a
request. The scrolling logo strip on the home page is JavaScript-driven (pauses on hover, static for reduced motion).

- Banks and figures live in `backend/app/banks.py` (7 banks, checked 2026-12-09, each with source links).
  Four banks have published product limits (max amount, max term, lowest advertised rate); three (Rabitabank, PASHA Bank,
  Yelo Bank) are listed as **"terms not verified"** because no limits were found (PASHA Bank's cash loan is for its salary-card holders).
- Rates and limits are **advertised / campaign figures** and change. Banks do **not** publish internal scoring
  cut-offs, so the pre-screen never invents them: it combines the published product limits with this platform's own
  rules and demo model. The result is labelled an estimate; each bank decides for itself.
- **Requests are only recorded in this platform's database. Nothing is transmitted to any bank** (no bank API access).
  A request needs the customer's explicit consent tick. Real submission would require agreements with the banks.
- Logos: real logo files are in `frontend-react/public/logos/<bank-id>.svg` and the UI shows only the logo (a neutral name badge
  appears only if a file is missing). Logos are trademarks - make sure you may display them. A test rejects unsafe SVGs.
- Roles: `customer` (check eligibility, compare banks, own requests), `officer` (+ batch, policy, model, all requests),
  `admin` (+ admin panel). The admin creates customer accounts. There is no open self-registration, because without
  identity verification (e.g. ASAN) anyone could register with someone else's FIN.

## Connecting the GenAI layer (Claude)
Without a key the app still works; AI panels show clearly-labelled template text. To enable real explanations:
1. Create an API key at console.anthropic.com (API usage is billed separately from any chat subscription).
2. Local: create `backend/.env` containing the single line `ANTHROPIC_API_KEY=your-key` (`chmod 600 backend/.env`), restart the backend.
   Server (Docker): put the same line in the project's `.env`, then `docker compose up -d`.
3. Log in as admin -> **Admin panel -> AI -> Test AI connection**. It makes one tiny real call and shows success or the exact
   error (wrong key, no balance, unknown model name). Override the model with `CLAUDE_MODEL=...` in the same `.env`.
Never commit `.env` and never paste the key into a chat. Customer names are never sent to the model.

## SMS, SİMA and myGov
- **SMS phone verification** is built (6-digit one-time codes, hashed, rate-limited). Set `SMS_PROVIDER` (see `.env.example`);
  with `off` (default) it is not offered or required; with `console` the code is printed in the backend terminal (development only).
- **SİMA** and **myGov** are not connected: no public developer documentation exists, access needs an official agreement.
  `backend/app/identity.py` is the plug-in point and `apply_result` enforces that the verified FIN equals the account's FIN.
- Full checklist, questions to ask each organisation, and message templates: **`docs/INTEGRATIONS.md`**.

## Accounts, verification and the credit check
- **Registration** (public page): full name, FIN, mobile number, password, 18+ and consent. New accounts are always `customer`.
  One FIN and one phone number can have only one account; registration is rate-limited per IP.
- **Identity**: a FIN is not a secret, so registering does not prove who you are. A customer cannot record bank requests
  until identity is confirmed: by **bank staff** in the admin panel ("Confirm identity"), or later by **SİMA KYC**.
  - SİMA (AzInTelecom) is **not connected**. No public developer documentation was found; integration needs an
    official partner agreement and credentials. `backend/app/identity.py` is the single place to plug it in
    (`SIMA_MODE=mock` gives a clearly-labelled local simulation for demos, ignored in production).
- **Credit check without a score**: customers declare what their Credit Bureau (AKB/Findoc) extract shows - active loans,
  monthly payments, overdue payments, past default, Stop-Kredit. A separate model variant and rule set use these
  (`backend/app/model.py` "declared", `rules.evaluate_declared`). Declared data is labelled **self-declared** until staff mark it
  **checked**. myGov is **not connected** either (no public API found); the status field already exists (`mygov_verified`).
- **Staff** (`officer`/`admin`) keep the original credit query, which uses a bank-internal demo score (300-850).
- A request to banks needs: confirmed identity + declared credit data + explicit consent. Requests are only **recorded**, never sent.

## Security model
- **Login = FIN + password.** Passwords (10-128 chars) are salted scrypt hashes. Session = signed token in an
  `httpOnly`, `SameSite=Strict` cookie (`Secure` in production), 8 h. 5 wrong passwords lock the account for 15 min.
- **Personal data is encrypted at rest** (AES-256-GCM): FIN, phone, name. Lookups use HMAC hashes, so duplicates are
  detected without storing the FIN. Phone numbers are masked in the admin panel. Keys derive from `DATA_KEY`.
  **Back `DATA_KEY` up: without it the encrypted fields cannot be read.** Names are never sent to the LLM.
- **SQL**: every query is parameterized (a test fails the build if SQL is built with f-strings).
- **Tamper evidence**: the audit log is an HMAC hash chain; "Verify log integrity" in the admin panel detects any edited,
  deleted or re-ordered row. In production the app connects as PostgreSQL role `app_user`, which can only INSERT/SELECT
  the audit table (UPDATE/DELETE/DROP are refused by the database). The owner credentials are used only by the one-shot
  `migrate` container. Honest limit: someone who steals **both** the database and `DATA_KEY` can rebuild the chain.
- Rate limits (login, register, AI, requests) live in the database, so they survive restarts.
- Security headers (CSP, `X-Frame-Options`, HSTS in production); no CORS; API docs disabled in production.
- Phone ownership is checked by SMS code when `SMS_PROVIDER` is configured. Not implemented: ASAN Login / SİMA, 2FA, password reset by e-mail/SMS.
- FIN and phone are personal data. Do not use real people's data before the legal and security review a bank requires.

## Run locally
**Easiest (macOS/Linux):** one command prepares everything and starts the app.
```bash
bash start.sh            # builds the web UI on first run, then open http://localhost:8000
bash start.sh backend    # API only (docs at http://localhost:8000/docs), no Node.js needed
```
It creates `backend/.venv`, installs the packages, asks once for the first admin FIN and password (only while no database
exists), and starts the server. Run it again any time; it reuses what it already built. Requires Python 3.10+ (and Node.js 18+ for the UI).

**Manual steps** (what the script does):
```bash
cd backend && python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
export ADMIN_FIN="ADM1234"; export ADMIN_PASSWORD="choose-a-long-password"   # first admin
uvicorn app.main:app --reload --port 8000
# second terminal, UI with hot reload (proxies /api to :8000):
cd frontend-react && npm install && npm run dev        # http://localhost:5173
```
Optional settings (GenAI key, SMS) go into `backend/.env`; see `.env.example`.
Customers sign up on the public page; log in with the admin FIN/password and open **Admin panel -> Users** to confirm a
customer's identity or to create officers. Development data lives in `backend/data/` (`app.db` + `dev.key`): keep the two files
together. A database created by an earlier version is migrated automatically on start (FINs become encrypted, the audit log is re-chained).

## Test
```bash
cd backend && pytest ../tests -q                 # SQLite
# PostgreSQL: run `python -m app.db init` as the owner (DATABASE_ADMIN_URL, APP_DB_PASSWORD), then set DATABASE_URL to app_user and run the same pytest
```

## Deploy to a real server (Docker + PostgreSQL + automatic HTTPS)
Prerequisites: a Linux VPS (Ubuntu 22.04+, 2 GB RAM recommended), a domain whose **A record points to the server IP**, ports 80/443 open.
```bash
curl -fsSL https://get.docker.com | sh                       # on the server
# copy the project to the server (scp / git clone), then:
cd caspian-horizon-bank
cp .env.example .env && nano .env      # fill SECRET_KEY, DATA_KEY, POSTGRES_PASSWORD, APP_DB_PASSWORD, ADMIN_*, DOMAIN
docker compose up -d --build
docker compose logs -f app
```
Open `https://YOUR_DOMAIN`. Start order: `db` -> `migrate` (tables + `app_user`) -> `app` -> `caddy` (HTTPS certificate).
- The database port is not published; only Caddy (80/443) is exposed.
- **Backups**: `BACKUP_DIR=/var/backups/chb BACKUP_PASSPHRASE_FILE=/root/.chb-backup-pass ./deploy/backup.sh` (cron it daily),
  restore with `./deploy/restore.sh <file>`. Copy backups **and** `DATA_KEY` off the server.
- Server hardening is yours: SSH keys only, firewall allowing 22/80/443, automatic security updates.
- Update: copy the new code, then `docker compose up -d --build`.
- The Docker files, Caddy and the backup scripts were written but **not run** in the environment where this project was built
  (no Docker there). The same code was tested against a real PostgreSQL server with the restricted role.

### Rehearse on your own computer first (free)
Install Docker Desktop, then in the project folder:
```bash
cp .env.example .env
# fill .env: DOMAIN=localhost, ADMIN_FIN, ADMIN_PASSWORD and the four secrets (see the commands in .env.example)
docker compose up -d --build        # first build takes several minutes
docker compose ps                   # db, app, caddy = Up; migrate = Exited (0) is correct
```
Open https://localhost and accept the browser's certificate warning (Caddy signs `localhost` with its own local certificate).
Stop with `docker compose down` (data is kept); `docker compose down -v` also deletes the database. `.dockerignore` keeps
`.env`, local data and `node_modules` out of the image.

## API
| Method | Path | Access |
|---|---|---|
| GET | /api/health | public |
| POST | /api/auth/register, /api/auth/login | public (rate-limited) |
| POST/GET | /api/auth/logout, /api/auth/me | session |
| GET | /api/public/banks | public |
| GET/POST | /api/me/status, /api/me/assess, /api/me/explain, /api/me/banks/compare, /api/me/banks/advice, /api/me/loan-requests | customer |
| GET | /api/policy, /api/model/info, /api/sample.csv | staff (officer/admin) |
| POST | /api/assess, /api/explain, /api/banks/compare, /api/banks/advice, /api/loan-requests | staff |
| POST | /api/batch | staff |
| GET | /api/banks | logged in |
| GET | /api/loan-requests | logged in (customers see only their own) |
| GET | /api/admin/users, /api/admin/stats, /api/admin/audit, /api/admin/audit/verify | admin |
| POST / PATCH | /api/admin/users, /api/admin/users/{fin} | admin |

## Not included yet
SİMA / myGov integration (needs official access), an SMS provider contract (code is ready), 2FA, password reset, CI, Azerbaijani translation of the in-app pages (landing/login/register are AZ + EN).
