"""Phase 3 tests for email templates, SMTP protocol, leader-only confirmation, and EmailLog."""

import asyncio
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.config import Settings
from app.email_service import (
    get_failed_member_ids,
    send_confirmation_emails_background,
    send_email,
)
from app.email_templates import render_confirmation_email
from app.main import app
from app.schemas import EventOut
from app.sheets_service import sheets_service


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


def _team_and_members():
    team = {
        "team_id": "TEAM-TK001",
        "event_id": "code-sprint",
        "team_name": "Data <Builders>",
        "leader_email": "alice@example.com",
    }
    members = [
        {
            "member_id": "MEM-1",
            "team_id": "TEAM-TK001",
            "event_id": "code-sprint",
            "name": "<script>alert(1)</script> Alice",
            "email": "alice@example.com",
            "is_leader": "yes",
        },
        {
            "member_id": "MEM-2",
            "team_id": "TEAM-TK001",
            "event_id": "code-sprint",
            "name": "Bob",
            "email": "bob@example.com",
            "is_leader": "no",
        },
    ]
    return team, members


def test_confirmation_template_escapes_html():
    team, members = _team_and_members()
    subject, html_body = render_confirmation_email(members[0], team, members, _event())

    assert "TEAM-TK001" in subject
    assert "Code Sprint" in html_body
    assert "TEAM-TK001" in html_body
    assert "Department of CSE (DATA SCIENCE)" in html_body
    # Script tags must be escaped so HTML injection is blocked
    assert "<script>" not in html_body
    assert "&lt;script&gt;" in html_body


def test_console_email_mode_succeeds():
    send_email("student@example.com", "Test Subject", "<p>Hello</p>")


def test_confirmation_sends_only_to_team_leader(monkeypatch):
    """When CONFIRMATION_LEADER_ONLY=true, only Member 1 (leader) gets the email."""
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "confirmation_leader_only", True)
    team, members = _team_and_members()
    monkeypatch.setattr(sheets_service, "get_email_logs", lambda: [])
    sent_to = []
    logged = []
    monkeypatch.setattr(
        "app.email_service.send_email",
        lambda to_email, subject, html_body, attachment=None: sent_to.append(to_email),
    )
    monkeypatch.setattr(
        sheets_service,
        "append_email_log",
        lambda **kwargs: logged.append(kwargs),
    )

    summary = asyncio.run(
        send_confirmation_emails_background(team, members, _event(), delay_seconds=0)
    )

    assert summary == {"sent": 1, "failed": 0, "skipped": 0, "deferred_limit": 0}
    assert sent_to == ["alice@example.com"]
    assert len(logged) == 1
    assert logged[0]["member_id"] == "MEM-1"


def test_confirmation_skips_already_sent_and_logs_attempts(monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "confirmation_leader_only", True)
    team, members = _team_and_members()
    monkeypatch.setattr(
        sheets_service,
        "get_email_logs",
        lambda: [
            {
                "member_id": "MEM-1",
                "event_id": "code-sprint",
                "mail_type": "confirmation",
                "status": "sent",
            }
        ],
    )
    logged = []
    monkeypatch.setattr(
        sheets_service,
        "append_email_log",
        lambda **kwargs: logged.append(kwargs),
    )

    summary = asyncio.run(
        send_confirmation_emails_background(team, members, _event(), delay_seconds=0)
    )

    assert summary == {"sent": 0, "failed": 0, "skipped": 1, "deferred_limit": 0}
    assert logged == []


def test_smtp_starttls_and_strips_app_password_spaces():
    cfg = Settings(
        email_mode="smtp",
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_user="hackthonfromds@gmail.com",
        smtp_password="abcd efgh ijkl mnop",
        smtp_from_email="hackthonfromds@gmail.com",
    )
    mock_server = MagicMock()
    mock_smtp_cm = MagicMock()
    mock_smtp_cm.__enter__.return_value = mock_server

    with patch("app.email_service.smtplib.SMTP", return_value=mock_smtp_cm) as smtp_cls:
        send_email("leader@tgpcet.edu", "Hi Leader", "<p>Confirmed</p>", settings=cfg)

    smtp_cls.assert_called_once_with("smtp.gmail.com", 587, timeout=30)
    mock_server.starttls.assert_called_once()
    mock_server.login.assert_called_once_with("hackthonfromds@gmail.com", "abcdefghijklmnop")
    mock_server.send_message.assert_called_once()


def test_smtp_ssl_port_465():
    cfg = Settings(
        email_mode="smtp",
        smtp_host="smtp.gmail.com",
        smtp_port=465,
        smtp_user="hackthonfromds@gmail.com",
        smtp_password="abcdefghijklmnop",
        smtp_from_email="hackthonfromds@gmail.com",
    )
    mock_server = MagicMock()
    mock_ssl_cm = MagicMock()
    mock_ssl_cm.__enter__.return_value = mock_server

    with patch("app.email_service.smtplib.SMTP_SSL", return_value=mock_ssl_cm) as ssl_cls:
        send_email("leader@tgpcet.edu", "Hi Leader", "<p>Confirmed</p>", settings=cfg)

    ssl_cls.assert_called_once_with("smtp.gmail.com", 465, timeout=30)
    mock_server.login.assert_called_once_with("hackthonfromds@gmail.com", "abcdefghijklmnop")
    mock_server.send_message.assert_called_once()


def test_failed_email_never_cancels_registration(monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "confirmation_leader_only", True)
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _event())
    monkeypatch.setattr(sheets_service, "find_registered_emails_for_event", lambda eid: set())
    team, members = _team_and_members()
    monkeypatch.setattr(
        sheets_service,
        "create_team_with_members",
        lambda **kwargs: (team, members),
    )
    monkeypatch.setattr(sheets_service, "get_email_logs", lambda: [])
    logged = []
    monkeypatch.setattr(
        sheets_service,
        "append_email_log",
        lambda **kwargs: logged.append(kwargs),
    )

    def boom(*args, **kwargs):
        raise RuntimeError("Simulated SMTP outage")

    monkeypatch.setattr("app.email_service.send_email", boom)

    client = TestClient(app)
    res = client.post(
        "/api/register",
        json={
            "event_id": "code-sprint",
            "team_name": "Resilient Team",
            "extra_answers": {"preferred_language": "Python"},
            "members": [
                {
                    "name": "Alice",
                    "email": "alice@example.com",
                    "phone": "9876543210",
                    "college": "TGPCET",
                    "branch": "CSE-DS",
                    "year": "3rd Year",
                }
            ],
        },
    )

    # Registration MUST still succeed with 201 Created!
    assert res.status_code == 201
    assert res.json()["team_id"] == "TEAM-TK001"
    # Failure MUST be recorded for the Team Leader only
    assert len(logged) == 1
    assert logged[0]["member_id"] == "MEM-1"
    assert logged[0]["status"] == "failed"
    assert "Simulated SMTP outage" in logged[0]["error"]


def test_get_failed_member_ids_excludes_later_sent(monkeypatch):
    monkeypatch.setattr(
        sheets_service,
        "get_email_logs",
        lambda: [
            {"member_id": "MEM-1", "event_id": "code-sprint", "mail_type": "confirmation", "status": "failed"},
            {"member_id": "MEM-1", "event_id": "code-sprint", "mail_type": "confirmation", "status": "sent"},
            {"member_id": "MEM-2", "event_id": "code-sprint", "mail_type": "confirmation", "status": "failed"},
        ],
    )
    assert get_failed_member_ids("code-sprint", "confirmation") == {"MEM-2"}
