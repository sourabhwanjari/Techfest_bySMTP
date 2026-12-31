"""Phase 5 tests updated for HttpOnly cookie auth + permission-gated sending."""

from fastapi.testclient import TestClient

from app.certificate_service import fit_font_size, generate_certificate_pdf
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
        rules="No internet.",
        instructions="Bring ID.",
        registration_open=True,
    )


def _login_admin(client: TestClient) -> dict:
    res = client.post("/api/admin/login", json={"password": TEST_ADMIN_PASSWORD})
    assert res.status_code == 200
    return {"X-CSRF-Token": res.json()["csrf_token"]}


def test_long_name_shrinks_font_size():
    short_size = fit_font_size("Aarav", "Helvetica-Bold", 34, 14, 620)
    long_name = "Venkatanarasimharajuvaripeta Subramanian Krishnamurthy Deshmukh"
    long_size = fit_font_size(long_name, "Helvetica-Bold", 34, 14, 620)
    assert short_size == 34
    assert 14 <= long_size < 34


def test_generate_participation_and_winner_pdf_in_memory():
    part_pdf = generate_certificate_pdf(
        participant_name="Aarav Sharma",
        event_name="Code Sprint",
        date_text="12/3/2027",
        member_id="MEM-PART01",
        college="TGPCET, Nagpur",
        team_name="Data Ninjas",
        position="",
    )
    win_pdf = generate_certificate_pdf(
        participant_name="Venkatanarasimharajuvaripeta Subramanian Krishnamurthy",
        event_name="Code Sprint",
        date_text="12/3/2027",
        member_id="MEM-WIN01",
        college="TGPCET, Nagpur",
        team_name="Data Ninjas",
        position="First",
    )
    assert part_pdf.startswith(b"%PDF-")
    assert win_pdf.startswith(b"%PDF-")


def test_preview_certificate_and_direct_send_blocked(monkeypatch):
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _event())
    monkeypatch.setattr(
        sheets_service,
        "get_all_teams",
        lambda: [{"team_id": "TEAM-1", "event_id": "code-sprint", "team_name": "Data Ninjas"}],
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
                "email": "aarav@tgpcet.edu",
                "college": "TGPCET, Nagpur",
                "attended": "yes",
                "position": "First",
            }
        ],
    )
    monkeypatch.setattr(sheets_service, "get_event_result", lambda eid: {"event_id": eid, "first_team_id": "TEAM-1"})
    monkeypatch.setattr(sheets_service, "ensure_certificate_id", lambda mid: f"CERT-{mid}")
    monkeypatch.setattr(sheets_service, "append_audit_log", lambda **kw: None)

    client = TestClient(app)
    headers = _login_admin(client)

    prev = client.get("/api/admin/preview/certificate/MEM-1")
    assert prev.status_code == 200
    assert prev.headers["content-type"] == "application/pdf"
    assert prev.content.startswith(b"%PDF-")

    # Direct bulk send without confirmation token MUST be rejected (403)
    direct = client.post("/api/admin/send/certificates/code-sprint", headers=headers)
    assert direct.status_code == 403
