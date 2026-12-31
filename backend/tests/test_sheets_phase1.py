"""Phase 1 unit tests for SheetsService (mocked gspread) and public endpoints."""

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from gspread.exceptions import APIError

from app.main import app
from app.sheets_service import SHEET_HEADERS, SheetsService, _retry_on_quota


def _make_fake_worksheet(values):
    """Build a lightweight fake gspread Worksheet."""
    ws = MagicMock()
    ws.get_all_values.return_value = values
    ws.row_values.return_value = values[0] if values else []
    return ws


def test_events_cache_60s():
    """Second get_events() call should hit memory cache instead of Google Sheets."""
    service = SheetsService()
    ws = _make_fake_worksheet(
        [
            SHEET_HEADERS["Events"],
            [
                "code-sprint",
                "Code Sprint",
                "Coding contest",
                "2026-03-15",
                "10:00 AM",
                "Lab 1",
                "1",
                "2",
                "No internet",
                "Bring ID",
                "yes",
            ],
        ]
    )
    service._spreadsheet = MagicMock()
    service._worksheets = {"Events": ws}

    first = service.get_events()
    second = service.get_events()

    assert len(first) == 1
    assert first[0].event_id == "code-sprint"
    assert first[0].max_size == 2
    assert first[0].registration_open is True
    assert second == first
    # Google Sheets should only be queried ONCE thanks to the 60s cache
    assert ws.get_all_values.call_count == 1


def test_batch_append_uses_raw_input():
    """Writes must use value_input_option='RAW' to prevent formula injection."""
    service = SheetsService()
    teams_ws = _make_fake_worksheet([SHEET_HEADERS["Teams"]])
    members_ws = _make_fake_worksheet([SHEET_HEADERS["Members"]])
    service._spreadsheet = MagicMock()
    service._worksheets = {"Teams": teams_ws, "Members": members_ws}

    team, members = service.create_team_with_members(
        event_id="code-sprint",
        team_name="=SUM(A1:A2)",
        members_data=[
            {
                "name": "=CMD|' /C calc'!A0",
                "email": "alice@example.com",
                "phone": "+91 9876543210",
                "college": "ABC College",
                "branch": "CSE",
                "year": "3rd",
            },
            {
                "name": "Bob",
                "email": "bob@example.com",
                "phone": "9876543211",
                "college": "ABC College",
                "branch": "ECE",
                "year": "2nd",
            },
        ],
    )

    assert team["team_id"].startswith("TEAM-")
    assert len(members) == 2
    assert members[0]["is_leader"] == "yes"
    assert members[1]["is_leader"] == "no"
    # Verify RAW input option and single batched call for all members
    assert members_ws.append_rows.call_count == 1
    assert members_ws.append_rows.call_args.kwargs["value_input_option"] == "RAW"
    assert teams_ws.append_rows.call_args.kwargs["value_input_option"] == "RAW"


def test_retry_on_429_quota_error():
    """Quota errors (429) should retry and succeed on a later attempt."""
    fake_response = MagicMock()
    fake_response.status_code = 429
    fake_response.text = "Quota exceeded"
    fake_response.json.return_value = {"error": {"code": 429, "message": "Quota exceeded"}}

    calls = {"count": 0}

    def flaky():
        calls["count"] += 1
        if calls["count"] < 2:
            raise APIError(fake_response)
        return "ok"

    with patch("app.sheets_service.time.sleep", return_value=None):
        assert _retry_on_quota(flaky, max_attempts=3) == "ok"
    assert calls["count"] == 2


def test_health_and_events_endpoints():
    """Verify FastAPI routes return expected JSON shapes."""
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["email_mode"] == "console"
