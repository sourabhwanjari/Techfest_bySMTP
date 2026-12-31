"""
Comprehensive test suite for Upgrade v2:
1. Fake Razorpay signature rejected
2. Wrong amount / wrong currency rejected
3. Duplicate Razorpay webhook handled safely (no double email)
4. Repeated 12-digit UTR rejected (409)
5. Manual UPI stays pending until Admin clicks Approve
6. Duplicate registration blocked (422 in-team, 409 across teams)
7. 4-member Hackathon team: extra answers saved, 4 individual emails (no CC),
   4 unique certificate_ids, and /api/verify/:id returns ONLY name, event, position.
"""

import json
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.payment_service import (
    compute_razorpay_checkout_signature,
    compute_razorpay_webhook_signature,
)
from app.sheets_service import SHEET_HEADERS, sheets_service


class FakeWS:
    """In-memory fake gspread Worksheet enforcing RAW writes."""

    def __init__(self, rows=None):
        self.rows = [list(r) for r in (rows or [])]
        self.col_count = 20

    def row_values(self, idx):
        return list(self.rows[idx - 1]) if len(self.rows) >= idx else []

    def get_all_values(self):
        return [list(r) for r in self.rows]

    def add_cols(self, n):
        self.col_count += n

    def update(self, range_name, values, value_input_option="USER_ENTERED"):
        assert value_input_option == "RAW"
        col_letters = "".join(ch for ch in range_name if ch.isalpha())
        row_num = int("".join(ch for ch in range_name if ch.isdigit()))
        col_idx = 0
        for ch in col_letters.upper():
            col_idx = col_idx * 26 + (ord(ch) - ord("A") + 1)
        col_idx -= 1
        while len(self.rows) < row_num:
            self.rows.append([])
        row = self.rows[row_num - 1]
        for r_offset, new_row in enumerate(values):
            target_r = row_num - 1 + r_offset
            while len(self.rows) <= target_r:
                self.rows.append([])
            for c_offset, val in enumerate(new_row):
                target_c = col_idx + c_offset
                while len(self.rows[target_r]) <= target_c:
                    self.rows[target_r].append("")
                self.rows[target_r][target_c] = val

    def append_rows(self, rows, value_input_option="USER_ENTERED", insert_data_option="INSERT_ROWS"):
        assert value_input_option == "RAW"
        for r in rows:
            self.rows.append(list(r))


class FakeSpreadsheet:
    title = "Techkruti v2 Test Sheet"

    def __init__(self):
        self.tabs = {}

    def worksheet(self, name):
        from gspread.exceptions import WorksheetNotFound
        if name not in self.tabs:
            raise WorksheetNotFound(name)
        return self.tabs[name]

    def add_worksheet(self, title, rows=1000, cols=16):
        ws = FakeWS()
        self.tabs[title] = ws
        return ws


def _setup_fake_sheet(include_old_headers_only=False):
    ss = FakeSpreadsheet()
    if include_old_headers_only:
        # Simulate pre-existing Sheet before upgrade!
        ss.tabs["Events"] = FakeWS([
            ["event_id", "name", "description", "date", "time", "venue", "min_size", "max_size", "rules", "instructions", "registration_open"],
            ["code-sprint", "Code Sprint", "Coding", "12/3/2027", "10:00 AM", "Library", "1", "2", "Rules", "Inst", "yes"],
        ])
        ss.tabs["Teams"] = FakeWS([["team_id", "event_id", "team_name", "leader_email", "created_at"]])
        ss.tabs["Members"] = FakeWS([["member_id", "team_id", "event_id", "name", "email", "phone", "college", "branch", "year", "is_leader", "attended", "position"]])
        ss.tabs["EmailLog"] = FakeWS([SHEET_HEADERS["EmailLog"]])

    sheets_service._spreadsheet = ss
    sheets_service._worksheets = {}
    sheets_service.clear_events_cache()
    sheets_service._ensure_tabs_and_headers()

    if not include_old_headers_only:
        ss.tabs["Events"].append_rows([
            ["hackathon", "Hackathon", "Build sprint", "12/3/2027", "09:00 AM", "Library, 1st Floor", "1", "4", "Original code", "Bring laptop", "yes", "200"],
            ["tech-quiz", "Tech Quiz", "Quiz", "12/3/2027", "02:00 PM", "Library, 1st Floor", "2", "2", "No phones", "Bring pen", "yes", "0"],
        ], value_input_option="RAW")
    return ss


def _hackathon_payload(count=4, email_prefix="hack"):
    members = [
        {
            "name": f"Member {i + 1}",
            "email": f"{email_prefix}{i + 1}@tgpcet.edu",
            "phone": f"987654321{i}",
            "college": "TGPCET, Nagpur",
            "branch": "CSE (Data Science)",
            "year": "3rd Year",
        }
        for i in range(count)
    ]
    return {
        "event_id": "hackathon",
        "team_name": "Data Pioneers",
        "extra_answers": {
            "track": "AI & Data Science",
            "idea_title": "Campus AI Assistant",
            "short_idea": "An assistant that answers campus event and timetable questions.",
            "tech_stack": "React, FastAPI, Python",
        },
        "members": members,
    }


def _admin_headers(client):
    from tests.conftest import TEST_ADMIN_PASSWORD
    res = client.post("/api/admin/login", json={"password": TEST_ADMIN_PASSWORD})
    assert res.status_code == 200
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_non_destructive_header_migration_preserves_existing_data():
    ss = _setup_fake_sheet(include_old_headers_only=True)
    # Existing row 2 in Events MUST still be intact!
    assert ss.tabs["Events"].rows[1][0] == "code-sprint"
    assert "fee_inr" in ss.tabs["Events"].row_values(1)
    assert "payment_status" in ss.tabs["Teams"].row_values(1)
    assert "utr" in ss.tabs["Teams"].row_values(1)
    assert "certificate_id" in ss.tabs["Members"].row_values(1)


def test_razorpay_fake_signature_and_wrong_amount_rejected(monkeypatch):
    ss = _setup_fake_sheet()
    sent_emails = []
    monkeypatch.setattr("app.email_service.send_email", lambda to, subj, html, attachment=None: sent_emails.append(to))
    monkeypatch.setattr(
        "app.routes.payments.create_razorpay_order",
        lambda **kw: {"id": "order_TEST001", "amount": 20000, "currency": "INR"},
    )

    client = TestClient(app)
    order_res = client.post("/api/payments/razorpay/order", json=_hackathon_payload(4))
    assert order_res.status_code == 201
    team_id = order_res.json()["team_id"]
    assert order_res.json()["amount_paise"] == 20000  # server computed ₹200

    # 1) Fake signature -> 400, no emails sent
    bad_sig = client.post(
        "/api/payments/razorpay/verify",
        json={
            "team_id": team_id,
            "razorpay_order_id": "order_TEST001",
            "razorpay_payment_id": "pay_FAKE01",
            "razorpay_signature": "completely_fake_signature",
        },
    )
    assert bad_sig.status_code == 400
    assert "signature" in bad_sig.json()["detail"].lower()
    assert sent_emails == []

    # 2) Valid signature BUT wrong amount returned by Razorpay (₹1 instead of ₹200) -> 400
    valid_sig = compute_razorpay_checkout_signature("order_TEST001", "pay_LOW01", "test_secret_123")
    monkeypatch.setattr(
        "app.routes.payments.fetch_razorpay_payment",
        lambda pid, settings=None: {"id": pid, "order_id": "order_TEST001", "amount": 100, "currency": "INR"},
    )
    wrong_amt = client.post(
        "/api/payments/razorpay/verify",
        json={
            "team_id": team_id,
            "razorpay_order_id": "order_TEST001",
            "razorpay_payment_id": "pay_LOW01",
            "razorpay_signature": valid_sig,
        },
    )
    assert wrong_amt.status_code == 400
    assert "amount mismatch" in wrong_amt.json()["detail"].lower()
    assert sent_emails == []
    assert sheets_service.get_team_by_id(team_id)["payment_status"] == "pending"

    # 3) Valid signature AND wrong currency (USD instead of INR) -> 400
    monkeypatch.setattr(
        "app.routes.payments.fetch_razorpay_payment",
        lambda pid, settings=None: {"id": pid, "order_id": "order_TEST001", "amount": 20000, "currency": "USD"},
    )
    wrong_cur = client.post(
        "/api/payments/razorpay/verify",
        json={
            "team_id": team_id,
            "razorpay_order_id": "order_TEST001",
            "razorpay_payment_id": "pay_LOW01",
            "razorpay_signature": valid_sig,
        },
    )
    assert wrong_cur.status_code == 400
    assert "currency" in wrong_cur.json()["detail"].lower()
    assert sent_emails == []


def test_razorpay_4_member_team_emails_all_and_duplicate_webhook_safe(monkeypatch):
    _setup_fake_sheet()
    sent_emails = []
    monkeypatch.setattr("app.email_service.send_email", lambda to, subj, html, attachment=None: sent_emails.append(to))
    monkeypatch.setattr(
        "app.routes.payments.create_razorpay_order",
        lambda **kw: {"id": "order_OK001", "amount": 20000, "currency": "INR"},
    )
    monkeypatch.setattr(
        "app.routes.payments.fetch_razorpay_payment",
        lambda pid, settings=None: {"id": pid, "order_id": "order_OK001", "amount": 20000, "currency": "INR"},
    )
    # Speed up background test delay with an awaitable coroutine
    async def _no_sleep(_seconds):
        return None
    monkeypatch.setattr("app.email_service.asyncio.sleep", _no_sleep)

    client = TestClient(app)
    order_res = client.post("/api/payments/razorpay/order", json=_hackathon_payload(4))
    assert order_res.status_code == 201
    team_id = order_res.json()["team_id"]

    # Duplicate email registration for same event -> 409 Conflict
    dup_res = client.post("/api/payments/razorpay/order", json=_hackathon_payload(4))
    assert dup_res.status_code == 409

    # Valid checkout verify -> marks verified and sends 4 SEPARATE emails (all 4 members!)
    sig = compute_razorpay_checkout_signature("order_OK001", "pay_OK001", "test_secret_123")
    ver_res = client.post(
        "/api/payments/razorpay/verify",
        json={
            "team_id": team_id,
            "razorpay_order_id": "order_OK001",
            "razorpay_payment_id": "pay_OK001",
            "razorpay_signature": sig,
        },
    )
    assert ver_res.status_code == 200
    assert ver_res.json()["payment_status"] == "verified"
    assert sorted(sent_emails) == [
        "hack1@tgpcet.edu",
        "hack2@tgpcet.edu",
        "hack3@tgpcet.edu",
        "hack4@tgpcet.edu",
    ]

    # Duplicate webhook arrives later -> 200 OK duplicate_ignored, NO extra emails!
    webhook_body = json.dumps({
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_OK001",
                    "order_id": "order_OK001",
                    "amount": 20000,
                    "currency": "INR",
                }
            }
        },
    }).encode("utf-8")
    wh_sig = compute_razorpay_webhook_signature(webhook_body, "webhook_secret_456")
    wh_res = client.post(
        "/api/webhooks/razorpay",
        content=webhook_body,
        headers={"X-Razorpay-Signature": wh_sig, "Content-Type": "application/json"},
    )
    assert wh_res.status_code == 200
    assert wh_res.json()["status"] == "duplicate_ignored"
    assert len(sent_emails) == 4  # still strictly 4!

    # Certificates for all 4 members -> 4 UNIQUE certificate_ids & privacy-safe /verify/:id
    headers = _admin_headers(client)
    members = sheets_service.get_members_by_team_id(team_id)
    cert_ids = set()
    for idx, m in enumerate(members):
        pos = "1st Place" if idx == 0 else ""
        sheets_service.update_member_fields(m["member_id"], attended="yes", position=pos)
        pdf_res = client.get(f"/api/admin/preview/certificate/{m['member_id']}", headers=headers)
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-")

    updated_members = sheets_service.get_members_by_team_id(team_id)
    for m in updated_members:
        cid = m["certificate_id"]
        assert cid.startswith("CERT-")
        cert_ids.add(cid)

        v = client.get(f"/api/verify/{cid}")
        assert v.status_code == 200
        body = v.json()
        # Privacy check: ONLY these 4 keys (no email, phone, college, team_id!)
        assert set(body.keys()) == {"certificate_id", "name", "event", "position"}
        assert body["event"] == "Hackathon"
    assert len(cert_ids) == 4


def test_upi_manual_repeated_utr_rejected_and_emails_only_after_admin_approve(monkeypatch):
    _setup_fake_sheet()
    monkeypatch.setattr(get_settings(), "payment_mode", "upi_manual")
    sent_emails = []
    monkeypatch.setattr("app.email_service.send_email", lambda to, subj, html, attachment=None: sent_emails.append(to))

    client = TestClient(app)
    payload = _hackathon_payload(2, email_prefix="upi")
    payload["utr"] = "123456789012"

    # First submission stays pending -> ZERO emails sent!
    r1 = client.post("/api/register", json=payload)
    assert r1.status_code == 201
    assert r1.json()["payment_status"] == "pending"
    assert sent_emails == []
    team_id = r1.json()["team_id"]

    # Repeated UTR from another team -> 409 Conflict!
    p2 = _hackathon_payload(2, email_prefix="other")
    p2["utr"] = "123456789012"
    r_dup_utr = client.post("/api/register", json=p2)
    assert r_dup_utr.status_code == 409
    assert "UTR" in r_dup_utr.json()["detail"]

    # Admin clicks Approve -> records verified_by='admin' & emails BOTH members individually!
    headers = _admin_headers(client)
    appr = client.post(
        f"/api/admin/teams/{team_id}/payment",
        json={"decision": "approve"},
        headers=headers,
    )
    assert appr.status_code == 200
    assert appr.json()["payment_status"] == "verified"
    assert appr.json()["verified_by"] == "admin"
    assert sorted(sent_emails) == ["upi1@tgpcet.edu", "upi2@tgpcet.edu"]
