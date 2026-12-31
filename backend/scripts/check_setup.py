"""
Quick diagnostic script to verify your live Google Sheets + SMTP setup.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts/check_setup.py
    .venv\\Scripts\\python.exe scripts/check_setup.py --send-test
"""

import argparse
import smtplib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.email_service import send_email  # noqa: E402
from app.sheets_service import sheets_service  # noqa: E402


def check_sheets() -> bool:
    print("\n1) Checking Google Sheets connection...")
    try:
        sheets_service.connect()
        events = sheets_service.get_events(force_refresh=True)
        print(f"   [OK] Connected! Found {len(events)} event(s) in Events tab.")
        for ev in events:
            print(f"        - {ev.event_id}: {ev.name} (size {ev.min_size}-{ev.max_size})")
        return True
    except Exception as exc:
        print(f"   [FAIL] Google Sheets: {exc}")
        return False


def check_smtp(send_test: bool) -> bool:
    cfg = get_settings()
    print(f"\n2) Checking Email (EMAIL_MODE={cfg.email_mode})...")
    if cfg.email_mode != "smtp":
        print(f"   [INFO] Currently set to '{cfg.email_mode}'. Set EMAIL_MODE=smtp in backend/.env to test SMTP.")
        return True

    password = cfg.smtp_password.replace(" ", "").strip()
    if not cfg.smtp_user or not password:
        print("   [FAIL] SMTP_USER or SMTP_PASSWORD is empty in backend/.env.")
        print("          Add your 16-character Gmail App Password to SMTP_PASSWORD.")
        return False

    try:
        if int(cfg.smtp_port) == 465:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=20) as server:
                server.login(cfg.smtp_user.strip(), password)
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=20) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(cfg.smtp_user.strip(), password)
        print(f"   [OK] SMTP login succeeded for {cfg.smtp_user} via {cfg.smtp_host}:{cfg.smtp_port}.")

        if send_test:
            target = cfg.admin_email or cfg.smtp_user
            send_email(
                to_email=target,
                subject="[Techkruti] SMTP Test Successful",
                html_body=(
                    "<h2>SMTP Setup Works!</h2>"
                    "<p>Your FastAPI backend can now send Team Leader confirmation emails "
                    "for Techkruti, TGPCET, Nagpur.</p>"
                ),
            )
            print(f"   [OK] Test email sent to {target}. Check your inbox!")
        return True
    except Exception as exc:
        print(f"   [FAIL] SMTP: {exc}")
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--send-test", action="store_true", help="Send a real test email to ADMIN_EMAIL")
    args = parser.parse_args()

    sheets_ok = check_sheets()
    smtp_ok = check_smtp(args.send_test)
    print("\nSummary:")
    print(f"  Google Sheets : {'READY' if sheets_ok else 'NEEDS SETUP'}")
    print(f"  SMTP Email    : {'READY' if smtp_ok else 'NEEDS SETUP'}")
    sys.exit(0 if (sheets_ok and smtp_ok) else 1)


if __name__ == "__main__":
    main()
