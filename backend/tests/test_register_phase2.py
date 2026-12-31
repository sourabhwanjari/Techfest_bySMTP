"""Phase 2 tests for POST /api/register validation, team sizes, and duplicate checks."""

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import EventOut
from app.sheets_service import sheets_service


def _sample_event(min_size=1, max_size=2, is_open=True):
    return EventOut(
        event_id="code-sprint",
        name="Code Sprint",
        description="Coding contest",
        date="2026-03-15",
        time="10:00 AM",
        venue="Computer Lab 1",
        min_size=min_size,
        max_size=max_size,
        rules="No internet.",
        instructions="Bring ID.",
        registration_open=is_open,
    )


def _member(name, email):
    return {
        "name": name,
        "email": email,
        "phone": "9876543210",
        "college": "ABC College",
        "branch": "CSE",
        "year": "3rd",
    }


def test_register_success(monkeypatch):
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _sample_event(1, 2))
    monkeypatch.setattr(sheets_service, "find_registered_emails_for_event", lambda eid: set())
    fake_create = MagicMock(
        return_value=(
            {"team_id": "TEAM-ABC123", "leader_email": "alice@example.com"},
            [],
        )
    )
    monkeypatch.setattr(sheets_service, "create_team_with_members", fake_create)

    client = TestClient(app)
    res = client.post(
        "/api/register",
        json={
            "event_id": "code-sprint",
            "team_name": "Byte Builders",
            "extra_answers": {"preferred_language": "Python"},
            "members": [_member("Alice", "Alice@Example.com")],
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["team_id"] == "TEAM-ABC123"
    assert data["leader_email"] == "alice@example.com"
    assert data["member_count"] == 1


def test_register_rejects_duplicate_inside_team():
    client = TestClient(app)
    res = client.post(
        "/api/register",
        json={
            "event_id": "code-sprint",
            "team_name": "Dupes",
            "members": [
                _member("Alice", "same@example.com"),
                _member("Bob", "SAME@example.com"),
            ],
        },
    )
    assert res.status_code == 422
    assert "Duplicate email inside team" in res.text


def test_register_rejects_already_registered_email(monkeypatch):
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _sample_event(1, 2))
    monkeypatch.setattr(
        sheets_service,
        "find_registered_emails_for_event",
        lambda eid: {"alice@example.com"},
    )

    client = TestClient(app)
    res = client.post(
        "/api/register",
        json={
            "event_id": "code-sprint",
            "team_name": "Retry Team",
            "extra_answers": {"preferred_language": "Python"},
            "members": [_member("Alice", "alice@example.com")],
        },
    )
    assert res.status_code == 409
    assert "alice@example.com" in res.json()["detail"]


def test_register_enforces_event_team_size(monkeypatch):
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _sample_event(2, 2))
    monkeypatch.setattr(sheets_service, "find_registered_emails_for_event", lambda eid: set())

    client = TestClient(app)
    res = client.post(
        "/api/register",
        json={
            "event_id": "code-sprint",
            "team_name": "Solo",
            "members": [_member("Alice", "solo@example.com")],
        },
    )
    assert res.status_code == 400
    assert "exactly 2 member(s)" in res.json()["detail"]


def test_register_rejects_closed_event(monkeypatch):
    monkeypatch.setattr(sheets_service, "get_event_by_id", lambda eid: _sample_event(1, 2, is_open=False))

    client = TestClient(app)
    res = client.post(
        "/api/register",
        json={
            "event_id": "code-sprint",
            "team_name": "Late Team",
            "members": [_member("Alice", "late@example.com")],
        },
    )
    assert res.status_code == 400
    assert "closed" in res.json()["detail"].lower()
