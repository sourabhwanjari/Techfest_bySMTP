"""
Safe helper script to ensure all 6 events exist in the Google Sheet `Events` tab.

Usage (from backend/):
    .venv\\Scripts\\python.exe scripts/seed_events.py

100% NON-DESTRUCTIVE:
- Keeps all existing event rows untouched.
- Adds only events whose event_id is missing (e.g. `hackathon`, `ideathon`).
- Fills blank `fee_inr` cells on existing events without overwriting custom fees.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.events_form_config import EVENT_FORM_CONFIGS  # noqa: E402
from app.sheets_service import sheets_service  # noqa: E402


def main() -> None:
    sheets_service.connect()
    existing_events = {
        e.event_id: e for e in sheets_service.get_events(force_refresh=True)
    }

    rows_to_add = []
    for event_id, cfg in EVENT_FORM_CONFIGS.items():
        if event_id in existing_events:
            # Fill fee_inr only if blank in sheet
            raw_rows = sheets_service._read_records("Events")
            match = next((r for r in raw_rows if r.get("event_id", "").strip() == event_id), None)
            if match and match.get("fee_inr", "").strip() == "":
                sheets_service._update_row_cells(
                    "Events", "event_id", event_id, {"fee_inr": str(cfg["fee_inr"])}
                )
                print(f"Filled default fee_inr={cfg['fee_inr']} for existing event: {event_id}")
            continue

        record = {
            "event_id": cfg["event_id"],
            "name": cfg["name"],
            "description": cfg["description"],
            "date": cfg["date"],
            "time": cfg["time"],
            "venue": cfg["venue"],
            "min_size": str(cfg["min_size"]),
            "max_size": str(cfg["max_size"]),
            "rules": cfg["rules"],
            "instructions": cfg["instructions"],
            "registration_open": "yes" if cfg["registration_open"] else "no",
            "fee_inr": str(cfg["fee_inr"]),
        }
        rows_to_add.append(sheets_service._build_aligned_row("Events", record))

    if rows_to_add:
        sheets_service._append_rows_raw("Events", rows_to_add)
        print(f"Added {len(rows_to_add)} new event(s) to the Events tab.")
    else:
        print("All 6 events already exist in the Events tab. Nothing added.")

    sheets_service.clear_events_cache()


if __name__ == "__main__":
    main()
