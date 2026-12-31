"""Phase 4 tests updated for HttpOnly cookie sessions + CSRF protection."""

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import EventOut
from app.sheets_service import sheets_service
from tests.conftest import TEST_ADMIN_PASSWORD


def _event():
    return EventOut(
        event_id="code-sprint",
        name="Code Sprint",
        description="Coding contest",
        date="12/3/2027",
        time="10:00 AM",
        venue="Library, 1st Floor, TGPCET, Nagpur",
        min_size=1,
        max_size=2,
        rules="No internet allowed.",
        instructions="Bring college ID.",
        registration_open=True,
    )


def _login_admin(client: TestClient) -> dict:
    res = client.post("/api/admin/login", json={"password": TEST_ADMIN_PASSWORD})
    assert res.status_code == 200
    csrf = res.json()["csrf_token"]
    return {"X-CSRF-Token": csrf}


def test_admin_routes_require_session_cookie():
    client = TestClient(app)
    assert client.get("/api/admin/registrations").status_code == 401
    assert client.get("/api/admin/email-stats?event_id=code-sprint").status_code == 401
    assert client.post("/api/admin/send/guidelines/code-sprint").status_code == 401


def test_admin_login_rejects_wrong_password():
    client = TestClient(app)
    res = client.post("/api/admin/login", json={"password": "wrong-password"})
    assert res.status_code == 401


def test_admin_filter_search_and_update(monkeypatch):
    monkeypatch.setattr(sheets_service, "get_events", lambda: [_event()])
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _event())
    monkeypatch.setattr(
        sheets_service,
        "get_all_teams",
        lambda: [{"team_id": "TEAM-1", "team_name": "Alpha", "created_at": "2026-12-25"}],
    )
    monkeypatch.setattr(
        sheets_service,
        "get_all_members",
        lambda: [
            {
                "member_id": "MEM-1",
                "team_id": "TEAM-1",
                "event_id": "code-sprint",
                "name": "Aarav Sharma",
                "email": "aarav@example.com",
                "phone": "9876543210",
                "college": "TGPCET",
                "branch": "CSE-DS",
                "year": "3rd Year",
                "is_leader": "yes",
                "attended": "no",
                "position": "",
            }
        ],
    )
    monkeypatch.setattr(
        sheets_service,
        "update_member_fields",
        lambda member_id, attended=None, position=None: {
            "member_id": member_id,
            "event_id": "code-sprint",
            "attended": attended or "no",
            "position": position or "",
        },
    )
    monkeypatch.setattr(sheets_service, "append_audit_log", lambda **kw: None)

    client = TestClient(app)
    headers = _login_admin(client)

    res = client.get("/api/admin/registrations?event_id=code-sprint&search=aarav")
    assert res.status_code == 200
    assert len(res.json()) == 1
    assert res.json()[0]["team_name"] == "Alpha"

    upd = client.patch(
        "/api/admin/members/MEM-1",
        json={"attended": "yes", "position": "First"},
        headers=headers,
    )
    assert upd.status_code == 200
    assert upd.json()["attended"] == "yes"


def test_admin_preview_stats_and_guidelines_send(monkeypatch):
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _event())
    monkeypatch.setattr(sheets_service, "get_all_teams", lambda: [])
    monkeypatch.setattr(
        sheets_service,
        "get_all_members",
        lambda: [
            {"member_id": "MEM-1", "event_id": "code-sprint", "name": "A", "email": "a@example.com", "attended": "yes"},
            {"member_id": "MEM-2", "event_id": "code-sprint", "name": "B", "email": "b@example.com", "attended": "no"},
        ],
    )
    monkeypatch.setattr(
        sheets_service,
        "get_email_logs",
        lambda: [
            {"member_id": "MEM-1", "event_id": "code-sprint", "mail_type": "guidelines", "status": "sent"},
            {"member_id": "MEM-2", "event_id": "code-sprint", "mail_type": "guidelines", "status": "failed"},
        ],
    )
    monkeypatch.setattr(sheets_service, "append_audit_log", lambda **kw: None)
    logged = []
    monkeypatch.setattr(sheets_service, "append_email_log", lambda **kw: logged.append(kw))

    client = TestClient(app)
    headers = _login_admin(client)

    prev = client.get("/api/admin/preview/guidelines/code-sprint")
    assert prev.status_code == 200
    assert "No internet allowed." in prev.json()["html"]

    stats = client.get("/api/admin/email-stats?event_id=code-sprint")
    assert stats.status_code == 200
    assert stats.json()["guidelines"] == {"total": 2, "sent": 1, "failed": 1, "pending": 0}

    send_res = client.post("/api/admin/send/guidelines/code-sprint", headers=headers)
    assert send_res.status_code == 200
    assert send_res.json()["queued"] == 1
    assert send_res.json()["skipped_already_sent"] == 1
    assert len(logged) == 1
    assert logged[0]["member_id"] == "MEM-2"
