# Techkruti — Event Registration, SMTP Emails & E-Certificates

A full-stack college technical fest registration web app built with **React (Vite + Tailwind CSS)**, **FastAPI**, **Google Sheets (`gspread`)**, **ReportLab** in-memory PDF certificates, and a unified email service (`EMAIL_MODE = console | smtp | gmail_api`).

> Built for **Techkruti — TGPCET, Nagpur** (Department of CSE - Data Science).

## Features
- **Public White & Royal-Blue UI:** Home, Events (6 competitions), config-driven 4-step registration form (`/register/:eventSlug`: Team → Members → Payment → Review), Success page, and public certificate verification (`/verify/:id`).
- **Google Sheets Database:** Auto-creates tabs & missing columns non-destructively (`Events`, `Teams`, `Members`, `EmailLog`, `Results`, `AuditLog`), 60s `Events` cache, `RAW` batch writes (prevents formula injection), exponential backoff on `429` quota errors, and registration lock.
- **Payment Verification (`PAYMENT_MODE = razorpay | upi_manual`):**
  - Free events skip payment automatically.
  - Razorpay: server-side order creation, HMAC-SHA256 checkout & webhook verification, amount/currency/order checks, duplicate webhook safety.
  - Manual UPI: QR + 12-digit UTR (rejects reused UTRs), stays `pending` until Admin approves.
- **Email Service (`EMAIL_MODE = console | smtp | gmail_api`):**
  - Styled HTML confirmation, guidelines, and certificate emails (escaped with `html.escape`).
  - Sent individually with no CC/BCC, background pacing (~1/sec), logged in `EmailLog`, idempotent skip, and Retry failed.
- **Hardened Admin Dashboard (`/admin` & `/admin/certificates`):**
  - Bcrypt password hash (`ADMIN_PASSWORD_HASH`, no default password).
  - HttpOnly, SameSite, Secure (production) cookie session with 30-min idle expiry + CSRF protection (`X-CSRF-Token`) + logout.
  - 5 wrong attempts → 15-min lockout (`423`).
  - First/Second/Third winner rank assignment (no ties/duplicates), Save/Lock/Unlock (password re-entry), `AuditLog`.
  - Permission-gated sending (`prepare-send` → recipient list + sample PDF + password re-entry + 5-min single-use token → `confirm-send`) respecting `DAILY_EMAIL_LIMIT`.
- **In-Memory PDF Certificates:** TGPCET-style white & blue A4 landscape templates (`backend/assets/`), auto-shrinking long participant & college names, unique random `CERT-...` verification IDs, single-member preview/download, and multi-page winning-team PDF print/download.

## Quick Local Setup

### 1. Backend
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
1. Place your Google Cloud Service Account JSON key at `backend/service-account.json` (gitignored!).
2. Share your Google Sheet as **Editor** with the `client_email` inside that JSON key.
3. Generate your admin password bcrypt hash and paste it into `backend/.env`:
   ```powershell
   python scripts/hash_password.py
   ```
4. Seed the 6 events & check your live setup:
   ```powershell
   python scripts/seed_events.py
   python scripts/check_setup.py
   ```
5. Start the API (**single worker** so registration locks & sessions stay consistent):
   ```powershell
   uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

### 2. Frontend
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev -- --host 127.0.0.1 --port 5173
```

## Run Tests
```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v
```
Tests run with `EMAIL_MODE=console` and mocked Google Sheets / Razorpay calls (33 tests covering locking, duplicate checks, formula-injection `RAW` writes, HMAC signature & amount checks, repeated UTR, leader/all-member emails, CSRF, lockout, single-use 5-min confirmation tokens, daily mail limits, and certificate PDFs).

## Security Note
Never commit `.env`, `service-account.json`, Gmail App Passwords, Razorpay secrets, or `ADMIN_PASSWORD_HASH`. All secret files are ignored by `.gitignore`.
