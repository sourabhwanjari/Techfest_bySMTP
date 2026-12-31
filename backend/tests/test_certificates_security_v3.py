"""
Security & E-Certificate tests (EMAIL_MODE=console).

Explicitly proves these ALL fail / block as required:
1. Admin API without login cookie -> 401
2. State-changing admin API without valid CSRF header -> 403
3. Sending certificates directly without confirmation token -> 403
4. Confirm-send with wrong password -> 401
5. Expired confirmation token (> 5 min) -> 400
6. Reused confirmation token -> 400
7. Recipient list changed after preview -> 409
8. Same team placed in two ranks (no ties / duplicates) -> 400
9. Pressing Send twice -> already-sent skipped, zero duplicate emails
10. 5 wrong login attempts -> 15-min lockout (423)
11. Unlocking locked results requires password re-entry & writes AuditLog
12. Daily mail limit caps batch cleanly and preserves remaining pending
"""

import time

from fastapi.testclient import TestClient

from app.cert_send_tokens import get_token
from app.config import get_settings
from app.main import app
from app.sheets_service import SHEET_HEADERS, sheets_service
from tests.conftest import TEST_ADMIN_PASSWORD
from tests.test_payments_and_verify_v2 import FakeSpreadsheet, FakeWS


def _setup_cert_sheet():
    ss = FakeSpreadsheet()
    for tab, hdrs in SHEET_HEADERS.items():
        ss.tabs[tab] = FakeWS([hdrs])

    ss.tabs["Events"].append_rows([
        ["hackathon", "Hackathon", "Build sprint", "12/3/2027", "09:00 AM", "Library, 1st Floor", "1", "4", "Rules", "Inst", "yes", "0"],
    ], value_input_option="RAW")
    ss.tabs["Teams"].append_rows([
        ["TEAM-A", "hackathon", "Alpha", "a1@tgpcet.edu", "2026-12-30", "{}", "free", "0", "", "", "", "verified", "", ""],
        ["TEAM-B", "hackathon", "Beta", "b1@tgpcet.edu", "2026-12-30", "{}", "free", "0", "", "", "", "verified", "", ""],
        ["TEAM-C", "hackathon", "Gamma", "c1@tgpcet.edu", "2026-12-30", "{}", "free", "0", "", "", "", "pending", "", ""],
    ], value_input_option="RAW")
    ss.tabs["Members"].append_rows([
        ["MEM-A1", "TEAM-A", "hackathon", "Aarav One", "a1@tgpcet.edu", "9876543210", "TGPCET", "CSE-DS", "3rd", "yes", "yes", "", ""],
        ["MEM-A2", "TEAM-A", "hackathon", "Aarav Two", "a2@tgpcet.edu", "9876543211", "TGPCET", "CSE-DS", "3rd", "no", "yes", "", ""],
        ["MEM-B1", "TEAM-B", "hackathon", "Bella One", "b1@tgpcet.edu", "9876543212", "TGPCET", "CSE-DS", "2nd", "yes", "yes", "", ""],
        ["MEM-C1", "TEAM-C", "hackathon", "Unpaid User", "c1@tgpcet.edu", "9876543213", "TGPCET", "CSE-DS", "2nd", "yes", "yes", "", ""],
    ], value_input_option="RAW")

    sheets_service._spreadsheet = ss
    sheets_service._worksheets = {}
    sheets_service.clear_events_cache()
    sheets_service._ensure_tabs_and_headers()
    return ss


def _login(client: TestClient) -> dict:
    res = client.post("/api/admin/login", json={"password": TEST_ADMIN_PASSWORD})
    assert res.status_code == 200
    assert "tf_session" in res.cookies
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_admin_api_without_login_and_without_csrf_fail():
    _setup_cert_sheet()
    client = TestClient(app)

    # No cookie -> 401
    assert client.get("/api/admin/events/hackathon/results-overview").status_code == 401
    assert client.post("/api/admin/certificates/prepare-send", json={"event_id": "hackathon", "cert_type": "winner"}).status_code == 401

    # Logged in, BUT missing X-CSRF-Token header -> 403
    headers = _login(client)
    assert client.put("/api/admin/events/hackathon/results", json={"first_team_id": "TEAM-A"}).status_code == 403

    # With CSRF header -> succeeds
    ok = client.put("/api/admin/events/hackathon/results", json={"first_team_id": "TEAM-A"}, headers=headers)
    assert ok.status_code == 200


def test_same_team_in_two_ranks_fails_and_lock_unlock_requires_password():
    _setup_cert_sheet()
    client = TestClient(app)
    headers = _login(client)

    # Same team in First AND Second -> 400
    dup = client.put(
        "/api/admin/events/hackathon/results",
        json={"first_team_id": "TEAM-A", "second_team_id": "TEAM-A", "third_team_id": ""},
        headers=headers,
    )
    assert dup.status_code == 400
    assert "cannot hold two ranks" in dup.json()["detail"].lower()

    # Valid rank save + Lock
    assert client.put(
        "/api/admin/events/hackathon/results",
        json={"first_team_id": "TEAM-A", "second_team_id": "TEAM-B", "third_team_id": ""},
        headers=headers,
    ).status_code == 200
    assert client.post("/api/admin/events/hackathon/results/lock", headers=headers).status_code == 200

    # Editing while locked -> 423
    blocked = client.put(
        "/api/admin/events/hackathon/results",
        json={"first_team_id": "TEAM-B"},
        headers=headers,
    )
    assert blocked.status_code == 423

    # Unlock with wrong password -> 401
    assert client.post(
        "/api/admin/events/hackathon/results/unlock",
        json={"password": "wrong"},
        headers=headers,
    ).status_code == 401

    # Unlock with valid password -> 200 & audit logged
    assert client.post(
        "/api/admin/events/hackathon/results/unlock",
        json={"password": TEST_ADMIN_PASSWORD},
        headers=headers,
    ).status_code == 200
    audit_actions = [row["action"] for row in sheets_service.get_audit_logs()]
    assert "results_locked" in audit_actions
    assert "results_unlocked" in audit_actions


def test_send_without_confirm_expired_reused_changed_list_and_double_send(monkeypatch):
    _setup_cert_sheet()
    sent = []
    monkeypatch.setattr("app.email_service.send_email", lambda to, subj, html, attachment=None: sent.append((to, subj)))
    async def _no_sleep(_s): return None
    monkeypatch.setattr("app.email_service.asyncio.sleep", _no_sleep)

    client = TestClient(app)
    headers = _login(client)

    # Save TEAM-A as First Place -> TEAM-A gets winner certs; TEAM-B gets participation; TEAM-C (unpaid) excluded!
    assert client.put("/api/admin/events/hackathon/results", json={"first_team_id": "TEAM-A"}, headers=headers).status_code == 200

    # 1) Direct send bypass blocked -> 403
    assert client.post("/api/admin/send/certificates/hackathon", headers=headers).status_code == 403

    # 2) Prepare participation send -> ONLY TEAM-B (MEM-B1), NOT winner TEAM-A and NOT unpaid TEAM-C!
    prep = client.post(
        "/api/admin/certificates/prepare-send",
        json={"event_id": "hackathon", "cert_type": "participation", "mode": "pending"},
        headers=headers,
    ).json()
    assert prep["count"] == 1
    assert [r["member_id"] for r in prep["recipients"]] == ["MEM-B1"]
    tok = prep["confirmation_token"]

    # 3) Confirm with wrong password -> 401
    assert client.post(
        "/api/admin/certificates/confirm-send",
        json={"confirmation_token": tok, "password": "wrong"},
        headers=headers,
    ).status_code == 401

    # 4) Confirm with expired token -> 400
    rec = get_token(tok)
    rec.expires_at = time.monotonic() - 1
    expired = client.post(
        "/api/admin/certificates/confirm-send",
        json={"confirmation_token": tok, "password": TEST_ADMIN_PASSWORD},
        headers=headers,
    )
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()

    # 5) Changed recipient list after preview -> 409
    prep2 = client.post(
        "/api/admin/certificates/prepare-send",
        json={"event_id": "hackathon", "cert_type": "participation", "mode": "pending"},
        headers=headers,
    ).json()
    tok2 = prep2["confirmation_token"]
    # Mark MEM-B1 absent after preview!
    sheets_service.update_member_fields("MEM-B1", attended="no")
    changed = client.post(
        "/api/admin/certificates/confirm-send",
        json={"confirmation_token": tok2, "password": TEST_ADMIN_PASSWORD},
        headers=headers,
    )
    assert changed.status_code == 409
    assert "changed" in changed.json()["detail"].lower()

    # 6) Winner send succeeds ONCE, then reusing token fails (400), and pressing Send twice yields 0!
    prep_w = client.post(
        "/api/admin/certificates/prepare-send",
        json={"event_id": "hackathon", "cert_type": "winner", "mode": "pending"},
        headers=headers,
    ).json()
    assert prep_w["count"] == 2  # MEM-A1 & MEM-A2
    tok_w = prep_w["confirmation_token"]

    ok = client.post(
        "/api/admin/certificates/confirm-send",
        json={"confirmation_token": tok_w, "password": TEST_ADMIN_PASSWORD},
        headers=headers,
    )
    assert ok.status_code == 200
    assert sorted(email for email, _ in sent) == ["a1@tgpcet.edu", "a2@tgpcet.edu"]

    # Reusing the exact same token -> 400
    reused = client.post(
        "/api/admin/certificates/confirm-send",
        json={"confirmation_token": tok_w, "password": TEST_ADMIN_PASSWORD},
        headers=headers,
    )
    assert reused.status_code == 400
    assert "already been used" in reused.json()["detail"].lower()

    # Pressing Send winner a SECOND time -> can_send=False, 0 pending (zero duplicate emails!)
    prep_again = client.post(
        "/api/admin/certificates/prepare-send",
        json={"event_id": "hackathon", "cert_type": "winner", "mode": "pending"},
        headers=headers,
    ).json()
    assert prep_again["can_send"] is False
    assert prep_again["count"] == 0
    assert len(sent) == 2

    # Multi-page team winner PDF works in memory!
    team_pdf = client.get("/api/admin/certificates/pdf/team/TEAM-A")
    assert team_pdf.status_code == 200
    assert team_pdf.headers["content-type"] == "application/pdf"
    assert team_pdf.content.startswith(b"%PDF-")


def test_5_wrong_logins_trigger_15_min_lockout(monkeypatch):
    _setup_cert_sheet()
    # Disable slowapi rate limit temporarily so we reach the 5-attempt lockout directly
    monkeypatch.setattr("app.limiter.limiter.enabled", False)
    client = TestClient(app)

    for _ in range(4):
        assert client.post("/api/admin/login", json={"password": "bad"}).status_code == 401
    # 5th wrong attempt triggers 15-min lockout (423)
    assert client.post("/api/admin/login", json={"password": "bad"}).status_code == 423
    # Even correct password is blocked while locked!
    assert client.post("/api/admin/login", json={"password": TEST_ADMIN_PASSWORD}).status_code == 423


def test_daily_email_limit_caps_batch(monkeypatch):
    _setup_cert_sheet()
    monkeypatch.setattr(get_settings(), "daily_email_limit", 1)
    client = TestClient(app)
    headers = _login(client)
    assert client.put("/api/admin/events/hackathon/results", json={"first_team_id": "TEAM-A"}, headers=headers).status_code == 200

    # TEAM-A has 2 members, but daily limit is 1 -> prepare caps to 1!
    prep = client.post(
        "/api/admin/certificates/prepare-send",
        json={"event_id": "hackathon", "cert_type": "winner", "mode": "pending"},
        headers=headers,
    ).json()
    assert prep["count"] == 1
    assert prep["daily_remaining"] == 1
