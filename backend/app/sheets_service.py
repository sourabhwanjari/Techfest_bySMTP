"""
Google Sheets database layer using gspread + a Service Account.

Key safeguards implemented here:
1. Non-destructive schema migration: creates missing tabs and ONLY appends
   missing header columns to the end of Row 1 (never deletes existing data).
2. Caches the Events tab in memory for 60 seconds to save API quota.
3. Uses value_input_option="RAW" for all writes to block formula injection.
4. Batches member rows in a single append call to reduce API calls.
5. Retries transient Google API errors (429 / 500 / 503) with backoff.
6. Provides an asyncio.Lock so simultaneous registrations cannot clash.
"""

import asyncio
import json
import logging
import random
import secrets
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar

import gspread
from google.oauth2.service_account import Credentials
from gspread.exceptions import APIError, WorksheetNotFound

from app.config import Settings, get_settings
from app.events_form_config import get_default_fee, get_extra_questions
from app.schemas import EventOut

logger = logging.getLogger(__name__)

# Scopes needed to read/write Google Sheets
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

# Exact sheet tab names and header columns required by the app.
# New columns are always appended at the END so existing sheet data stays aligned!
SHEET_HEADERS: Dict[str, List[str]] = {
    "Events": [
        "event_id",
        "name",
        "description",
        "date",
        "time",
        "venue",
        "min_size",
        "max_size",
        "rules",
        "instructions",
        "registration_open",
        "fee_inr",
    ],
    "Teams": [
        "team_id",
        "event_id",
        "team_name",
        "leader_email",
        "created_at",
        "extra_answers",
        "payment_mode",
        "amount",
        "order_id",
        "payment_id",
        "utr",
        "payment_status",
        "verified_by",
        "verified_at",
    ],
    "Members": [
        "member_id",
        "team_id",
        "event_id",
        "name",
        "email",
        "phone",
        "college",
        "branch",
        "year",
        "is_leader",
        "attended",
        "position",
        "certificate_id",
    ],
    "EmailLog": [
        "log_id",
        "member_id",
        "event_id",
        "mail_type",
        "status",
        "sent_at",
        "error",
    ],
    "Results": [
        "event_id",
        "first_team_id",
        "second_team_id",
        "third_team_id",
        "locked",
        "locked_at",
        "locked_by",
        "updated_at",
    ],
    "AuditLog": [
        "audit_id",
        "timestamp",
        "action",
        "actor",
        "event_id",
        "details",
    ],
}

T = TypeVar("T")


def _to_bool(value: Any, default: bool = False) -> bool:
    """Convert spreadsheet string values like 'yes', 'true', '1' to bool."""
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"yes", "true", "1", "open", "y"}:
        return True
    if text in {"no", "false", "0", "closed", "n"}:
        return False
    return default


def _to_int(value: Any, default: int = 0) -> int:
    """Safely convert a cell value to an integer."""
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def _raw_cell(value: Any) -> str:
    """Always store strings as-is (paired with value_input_option='RAW')."""
    if value is None:
        return ""
    return str(value)


def _retry_on_quota(func: Callable[[], T], max_attempts: int = 4) -> T:
    """
    Retry Google Sheets API calls when hitting rate limits (429)
    or temporary server errors (500, 503) using exponential backoff.
    """
    last_error: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except APIError as exc:
            status_code = getattr(exc.response, "status_code", None)
            if status_code not in {429, 500, 503} or attempt == max_attempts:
                raise
            last_error = exc
            wait_seconds = (2 ** (attempt - 1)) + random.uniform(0.1, 0.5)
            logger.warning(
                "Google Sheets API error %s (attempt %s/%s). Retrying in %.2fs...",
                status_code,
                attempt,
                max_attempts,
                wait_seconds,
            )
            time.sleep(wait_seconds)
    assert last_error is not None
    raise last_error


class SheetsService:
    """Manages connection, caching, locking, and CRUD for Google Sheets."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._spreadsheet: Optional[gspread.Spreadsheet] = None
        self._worksheets: Dict[str, gspread.Worksheet] = {}

        # 60-second in-memory cache for the Events tab
        self._events_cache: Optional[List[EventOut]] = None
        self._events_cache_expires_at: float = 0.0

        # Lock around registration & payment verification (run uvicorn with --workers 1)
        self.registration_lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        return self._spreadsheet is not None

    @property
    def has_valid_events_cache(self) -> bool:
        return (
            self._events_cache is not None
            and time.monotonic() < self._events_cache_expires_at
        )

    def _build_credentials(self) -> Credentials:
        """Load Service Account credentials from JSON string or JSON file."""
        if self.settings.google_service_account_json.strip():
            info = json.loads(self.settings.google_service_account_json)
            return Credentials.from_service_account_info(info, scopes=SCOPES)

        if self.settings.google_service_account_file.strip():
            return Credentials.from_service_account_file(
                self.settings.google_service_account_file,
                scopes=SCOPES,
            )

        raise RuntimeError(
            "Google Service Account credentials are not configured. "
            "Set GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_SERVICE_ACCOUNT_JSON in .env."
        )

    def connect(self) -> None:
        """Open the target spreadsheet and safely ensure tabs & missing columns exist."""
        if not self.settings.google_sheet_id.strip():
            raise RuntimeError("GOOGLE_SHEET_ID is not set in .env.")

        creds = self._build_credentials()
        client = gspread.authorize(creds)
        self._spreadsheet = _retry_on_quota(
            lambda: client.open_by_key(self.settings.google_sheet_id.strip())
        )
        self._ensure_tabs_and_headers()
        logger.info("Connected to Google Sheet '%s'.", self._spreadsheet.title)

    def _require_spreadsheet(self) -> gspread.Spreadsheet:
        if self._spreadsheet is None:
            self.connect()
        assert self._spreadsheet is not None
        return self._spreadsheet

    def _ensure_tabs_and_headers(self) -> None:
        """
        Create missing tabs and SAFELY append any missing columns to Row 1.
        Never deletes, clears, or shifts existing data rows.
        """
        spreadsheet = self._require_spreadsheet()
        for tab_name, expected_headers in SHEET_HEADERS.items():
            try:
                ws = _retry_on_quota(lambda t=tab_name: spreadsheet.worksheet(t))
            except WorksheetNotFound:
                logger.info("Creating missing Google Sheet tab: %s", tab_name)
                ws = _retry_on_quota(
                    lambda t=tab_name, cols=len(expected_headers): spreadsheet.add_worksheet(
                        title=t, rows=1000, cols=max(cols, 16)
                    )
                )

            existing_headers = [h.strip() for h in _retry_on_quota(lambda w=ws: w.row_values(1))]
            if not existing_headers:
                logger.info("Writing headers to tab: %s", tab_name)
                _retry_on_quota(
                    lambda w=ws, h=expected_headers: w.update(
                        range_name="A1",
                        values=[h],
                        value_input_option="RAW",
                    )
                )
            else:
                missing = [col for col in expected_headers if col not in existing_headers]
                if missing:
                    start_col = len(existing_headers) + 1
                    end_col = start_col + len(missing) - 1
                    # Expand sheet columns if needed before updating Row 1
                    current_cols = getattr(ws, "col_count", end_col)
                    if isinstance(current_cols, int) and end_col > current_cols:
                        _retry_on_quota(lambda w=ws, n=end_col - current_cols: w.add_cols(n))
                    start_a1 = gspread.utils.rowcol_to_a1(1, start_col)
                    logger.info("Appending missing columns to %s: %s", tab_name, missing)
                    _retry_on_quota(
                        lambda w=ws, cell=start_a1, m=missing: w.update(
                            range_name=cell,
                            values=[m],
                            value_input_option="RAW",
                        )
                    )
            self._worksheets[tab_name] = ws

    def _get_worksheet(self, tab_name: str) -> gspread.Worksheet:
        if tab_name not in self._worksheets:
            self._ensure_tabs_and_headers()
        return self._worksheets[tab_name]

    def _get_headers(self, ws: gspread.Worksheet, tab_name: str) -> List[str]:
        row1 = [h.strip() for h in _retry_on_quota(lambda: ws.row_values(1))]
        return row1 if row1 else SHEET_HEADERS[tab_name]

    def _read_records(self, tab_name: str) -> List[Dict[str, str]]:
        """Read all data rows as dicts keyed by actual header name (keeping leading zeros)."""
        ws = self._get_worksheet(tab_name)
        rows = _retry_on_quota(lambda: ws.get_all_values())
        if len(rows) <= 1:
            return []

        sheet_headers = [h.strip() for h in rows[0]] if rows[0] else SHEET_HEADERS[tab_name]
        records: List[Dict[str, str]] = []
        for row in rows[1:]:
            if not any(cell.strip() for cell in row):
                continue
            record: Dict[str, str] = {}
            for idx, header in enumerate(sheet_headers):
                if not header:
                    continue
                record[header] = row[idx] if idx < len(row) else ""
            records.append(record)
        return records

    def _append_rows_raw(self, tab_name: str, rows: List[List[Any]]) -> None:
        if not rows:
            return
        ws = self._get_worksheet(tab_name)
        safe_rows = [[_raw_cell(cell) for cell in row] for row in rows]
        _retry_on_quota(
            lambda: ws.append_rows(
                safe_rows,
                value_input_option="RAW",
                insert_data_option="INSERT_ROWS",
            )
        )

    def _build_aligned_row(
        self, tab_name: str, record: Dict[str, Any]
    ) -> List[str]:
        """Build a row list ordered strictly to match the worksheet's actual Row 1 headers."""
        ws = self._get_worksheet(tab_name)
        headers = self._get_headers(ws, tab_name)
        return [_raw_cell(record.get(col, "")) for col in headers]

    def _update_row_cells(
        self, tab_name: str, match_col: str, match_val: str, updates: Dict[str, Any]
    ) -> Optional[Dict[str, str]]:
        """Find one row by `match_col == match_val` and update specified cells with RAW input."""
        ws = self._get_worksheet(tab_name)
        rows = _retry_on_quota(lambda: ws.get_all_values())
        if len(rows) <= 1:
            return None

        headers = [h.strip() for h in rows[0]]
        if match_col not in headers:
            return None
        match_idx = headers.index(match_col)
        target = match_val.strip()

        for row_idx in range(1, len(rows)):
            row = list(rows[row_idx])
            if match_idx < len(row) and row[match_idx].strip() == target:
                while len(row) < len(headers):
                    row.append("")
                sheet_row_num = row_idx + 1
                for col_name, new_val in updates.items():
                    if col_name not in headers:
                        continue
                    col_idx = headers.index(col_name)
                    safe_val = _raw_cell(new_val)
                    row[col_idx] = safe_val
                    cell = gspread.utils.rowcol_to_a1(sheet_row_num, col_idx + 1)
                    _retry_on_quota(
                        lambda c=cell, v=safe_val: ws.update(
                            range_name=c,
                            values=[[v]],
                            value_input_option="RAW",
                        )
                    )
                return dict(zip(headers, row))
        return None

    # ------------------------------------------------------------------
    # Events (cached for 60 seconds)
    # ------------------------------------------------------------------
    def clear_events_cache(self) -> None:
        self._events_cache = None
        self._events_cache_expires_at = 0.0

    def get_events(self, force_refresh: bool = False) -> List[EventOut]:
        now = time.monotonic()
        if (
            not force_refresh
            and self._events_cache is not None
            and now < self._events_cache_expires_at
        ):
            return self._events_cache

        raw_rows = self._read_records("Events")
        events: List[EventOut] = []
        for row in raw_rows:
            event_id = row.get("event_id", "").strip()
            name = row.get("name", "").strip()
            if not event_id or not name:
                continue

            min_size = max(1, min(4, _to_int(row.get("min_size"), 1)))
            max_size = max(min_size, min(4, _to_int(row.get("max_size"), min_size)))
            raw_fee = row.get("fee_inr", "").strip()
            fee_inr = max(0, _to_int(raw_fee, 0)) if raw_fee != "" else get_default_fee(event_id)

            events.append(
                EventOut(
                    event_id=event_id,
                    name=name,
                    description=row.get("description", "").strip(),
                    date=row.get("date", "").strip(),
                    time=row.get("time", "").strip(),
                    venue=row.get("venue", "").strip(),
                    min_size=min_size,
                    max_size=max_size,
                    fee_inr=fee_inr,
                    rules=row.get("rules", "").strip(),
                    instructions=row.get("instructions", "").strip(),
                    registration_open=_to_bool(row.get("registration_open"), True),
                    extra_questions=get_extra_questions(event_id),
                )
            )

        self._events_cache = events
        self._events_cache_expires_at = now + self.settings.events_cache_ttl_seconds
        return events

    def get_event_by_id(self, event_id: str) -> Optional[EventOut]:
        target = event_id.strip()
        for event in self.get_events():
            if event.event_id == target:
                return event
        return None

    # ------------------------------------------------------------------
    # Teams & Members
    # ------------------------------------------------------------------
    def get_all_teams(self) -> List[Dict[str, str]]:
        return self._read_records("Teams")

    def get_all_members(self) -> List[Dict[str, str]]:
        return self._read_records("Members")

    def get_team_by_id(self, team_id: str) -> Optional[Dict[str, str]]:
        target = team_id.strip()
        return next((t for t in self.get_all_teams() if t.get("team_id", "").strip() == target), None)

    def get_team_by_order_id(self, order_id: str) -> Optional[Dict[str, str]]:
        target = order_id.strip()
        return next((t for t in self.get_all_teams() if t.get("order_id", "").strip() == target), None)

    def get_members_by_team_id(self, team_id: str) -> List[Dict[str, str]]:
        target = team_id.strip()
        return [m for m in self.get_all_members() if m.get("team_id", "").strip() == target]

    def find_registered_emails_for_event(self, event_id: str) -> set[str]:
        target_event = event_id.strip()
        return {
            row.get("email", "").strip().lower()
            for row in self.get_all_members()
            if row.get("event_id", "").strip() == target_event and row.get("email")
        }

    def find_used_utrs(self) -> set[str]:
        """Return set of all UTR numbers already submitted (case/space trimmed)."""
        return {
            row.get("utr", "").strip()
            for row in self.get_all_teams()
            if row.get("utr", "").strip()
        }

    def generate_id(self, prefix: str) -> str:
        return f"{prefix}-{uuid.uuid4().hex[:6].upper()}"

    def generate_certificate_id(self) -> str:
        """Generate a cryptographically random, unguessable certificate ID."""
        return f"CERT-{secrets.token_hex(8).upper()}"

    def create_team_with_members(
        self,
        event_id: str,
        team_name: str,
        members_data: List[Dict[str, Any]],
        extra_answers: Optional[Dict[str, str]] = None,
        payment_mode: str = "free",
        amount: int = 0,
        order_id: str = "",
        payment_id: str = "",
        utr: str = "",
        payment_status: str = "verified",
        verified_by: str = "",
        verified_at: str = "",
    ) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
        """
        Save one team row and batch-save all member rows using RAW input.
        Callers MUST hold self.registration_lock and run duplicate/UTR checks first.
        """
        team_id = self.generate_id("TEAM")
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        leader_email = members_data[0]["email"].strip().lower()

        team_record: Dict[str, str] = {
            "team_id": team_id,
            "event_id": event_id,
            "team_name": team_name,
            "leader_email": leader_email,
            "created_at": created_at,
            "extra_answers": json.dumps(extra_answers or {}, ensure_ascii=False),
            "payment_mode": payment_mode,
            "amount": str(amount),
            "order_id": order_id,
            "payment_id": payment_id,
            "utr": utr,
            "payment_status": payment_status,
            "verified_by": verified_by,
            "verified_at": verified_at,
        }
        team_row = self._build_aligned_row("Teams", team_record)

        member_rows: List[List[str]] = []
        member_records: List[Dict[str, str]] = []
        for index, member in enumerate(members_data):
            member_id = self.generate_id("MEM")
            rec: Dict[str, str] = {
                "member_id": member_id,
                "team_id": team_id,
                "event_id": event_id,
                "name": member["name"],
                "email": member["email"].strip().lower(),
                "phone": member["phone"],
                "college": member["college"],
                "branch": member["branch"],
                "year": member["year"],
                "is_leader": "yes" if index == 0 else "no",
                "attended": "no",
                "position": "",
                "certificate_id": "",
            }
            member_records.append(rec)
            member_rows.append(self._build_aligned_row("Members", rec))

        self._append_rows_raw("Teams", [team_row])
        self._append_rows_raw("Members", member_rows)
        return team_record, member_records

    def update_team_payment(
        self,
        team_id: str,
        payment_status: str,
        payment_id: Optional[str] = None,
        verified_by: Optional[str] = None,
        verified_at: Optional[str] = None,
    ) -> Optional[Dict[str, str]]:
        updates: Dict[str, Any] = {"payment_status": payment_status}
        if payment_id is not None:
            updates["payment_id"] = payment_id
        if verified_by is not None:
            updates["verified_by"] = verified_by
        if verified_at is not None:
            updates["verified_at"] = verified_at
        return self._update_row_cells("Teams", "team_id", team_id, updates)

    def update_member_fields(
        self,
        member_id: str,
        attended: Optional[str] = None,
        position: Optional[str] = None,
        certificate_id: Optional[str] = None,
    ) -> Optional[Dict[str, str]]:
        updates: Dict[str, Any] = {}
        if attended is not None:
            updates["attended"] = "yes" if _to_bool(attended) else "no"
        if position is not None:
            updates["position"] = position.strip()
        if certificate_id is not None:
            updates["certificate_id"] = certificate_id.strip()
        if not updates:
            return None
        return self._update_row_cells("Members", "member_id", member_id, updates)

    def ensure_certificate_id(self, member_id: str) -> str:
        """Return existing certificate_id for a member, or create and persist a new one."""
        members = self.get_all_members()
        member = next((m for m in members if m.get("member_id", "").strip() == member_id.strip()), None)
        if member is None:
            raise ValueError(f"Member '{member_id}' not found.")

        existing = member.get("certificate_id", "").strip()
        if existing:
            return existing

        new_id = self.generate_certificate_id()
        self.update_member_fields(member_id=member_id, certificate_id=new_id)
        return new_id

    def get_member_by_certificate_id(self, certificate_id: str) -> Optional[Dict[str, str]]:
        target = certificate_id.strip().upper()
        if not target:
            return None
        return next(
            (
                m
                for m in self.get_all_members()
                if m.get("certificate_id", "").strip().upper() == target
            ),
            None,
        )

    # ------------------------------------------------------------------
    # Results (3 ranks per event + lock state)
    # ------------------------------------------------------------------
    def get_event_result(self, event_id: str) -> Dict[str, str]:
        target = event_id.strip()
        row = next(
            (r for r in self._read_records("Results") if r.get("event_id", "").strip() == target),
            None,
        )
        if row:
            return row
        return {
            "event_id": target,
            "first_team_id": "",
            "second_team_id": "",
            "third_team_id": "",
            "locked": "no",
            "locked_at": "",
            "locked_by": "",
            "updated_at": "",
        }

    def save_event_result(
        self,
        event_id: str,
        first_team_id: str = "",
        second_team_id: str = "",
        third_team_id: str = "",
        locked: str = "no",
        locked_at: str = "",
        locked_by: str = "",
    ) -> Dict[str, str]:
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        record = {
            "event_id": event_id.strip(),
            "first_team_id": first_team_id.strip(),
            "second_team_id": second_team_id.strip(),
            "third_team_id": third_team_id.strip(),
            "locked": "yes" if _to_bool(locked) else "no",
            "locked_at": locked_at,
            "locked_by": locked_by,
            "updated_at": now_iso,
        }
        updated = self._update_row_cells("Results", "event_id", event_id, record)
        if updated is not None:
            return updated
        row = self._build_aligned_row("Results", record)
        self._append_rows_raw("Results", [row])
        return record

    # ------------------------------------------------------------------
    # AuditLog (security events: login, ranks, lock/unlock, sends)
    # ------------------------------------------------------------------
    def append_audit_log(
        self,
        action: str,
        actor: str = "admin",
        event_id: str = "",
        details: str = "",
    ) -> Dict[str, str]:
        audit_id = self.generate_id("AUD")
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        record = {
            "audit_id": audit_id,
            "timestamp": ts,
            "action": action,
            "actor": actor,
            "event_id": event_id,
            "details": str(details or "")[:500],
        }
        row = self._build_aligned_row("AuditLog", record)
        self._append_rows_raw("AuditLog", [row])
        return record

    def get_audit_logs(self, limit: int = 100) -> List[Dict[str, str]]:
        rows = self._read_records("AuditLog")
        return list(reversed(rows[-limit:]))

    def count_emails_sent_today_utc(self) -> int:
        """Count how many emails were logged as 'sent' today (UTC)."""
        today = datetime.now(timezone.utc).date().isoformat()
        count = 0
        for log in self.get_email_logs():
            if (
                log.get("status", "").strip().lower() == "sent"
                and log.get("sent_at", "").startswith(today)
            ):
                count += 1
        return count

    # ------------------------------------------------------------------
    # EmailLog
    # ------------------------------------------------------------------
    def get_email_logs(self) -> List[Dict[str, str]]:
        return self._read_records("EmailLog")

    def append_email_log(
        self,
        member_id: str,
        event_id: str,
        mail_type: str,
        status: str,
        error: str = "",
    ) -> Dict[str, str]:
        log_id = self.generate_id("LOG")
        sent_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        record = {
            "log_id": log_id,
            "member_id": member_id,
            "event_id": event_id,
            "mail_type": mail_type,
            "status": status,
            "sent_at": sent_at,
            "error": error[:500],
        }
        row = self._build_aligned_row("EmailLog", record)
        self._append_rows_raw("EmailLog", [row])
        return record


# Shared singleton instance used across FastAPI routes
sheets_service = SheetsService()
