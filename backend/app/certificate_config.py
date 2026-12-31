"""
Single configuration file for PDF certificate text positions and styling.

Matches the white & royal-blue TGPCET A4 Landscape template:
- Width  : 841.89 pt
- Height : 595.28 pt
- Origin (0, 0) is at the BOTTOM-LEFT corner.
- x = 420.94 is exact horizontal center.

Replace the PNG files in backend/assets/ anytime with your own official Canva
design (1684 x 1190 px) and tweak only the coordinates below if needed.
"""

from pathlib import Path
from typing import Any, Dict

from reportlab.lib.pagesizes import A4, landscape

PAGE_WIDTH, PAGE_HEIGHT = landscape(A4)  # 841.89 x 595.28 points
CENTER_X = PAGE_WIDTH / 2

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
TEMPLATES_DIR = ASSETS_DIR / "templates"
PARTICIPATION_TEMPLATE = ASSETS_DIR / "certificate_participation.png"
WINNER_TEMPLATE = ASSETS_DIR / "certificate_winner.png"

# Colors matching the TGPCET certificate & white/blue UI
NAVY_HEX = "#0F3D6E"
MAROON_HEX = "#9B2C2C"
GOLD_HEX = "#B45309"
TEXT_DARK_HEX = "#1E293B"
TEXT_MUTED_HEX = "#475569"

# Text layout for dynamic ReportLab fields
TEXT_FIELDS: Dict[str, Dict[str, Any]] = {
    # Line 1 blank: participant name
    "participant_name": {
        "x": 526,
        "y": 340,
        "font": "Times-BoldItalic",
        "max_font_size": 21,
        "min_font_size": 10,
        "max_width": 318,
        "color": NAVY_HEX,
    },
    # Line 2 blank (winner): college name
    "college_winner": {
        "x": 245,
        "y": 298,
        "font": "Times-BoldItalic",
        "max_font_size": 17,
        "min_font_size": 9,
        "max_width": 250,
        "color": NAVY_HEX,
    },
    # Line 2 blank (participation): wider college name blank
    "college_participation": {
        "x": 280,
        "y": 298,
        "font": "Times-BoldItalic",
        "max_font_size": 18,
        "min_font_size": 9,
        "max_width": 325,
        "color": NAVY_HEX,
    },
    # Line 2 right blank (winner only): rank ("First", "Second", "Third")
    "rank": {
        "x": 598,
        "y": 298,
        "font": "Times-BoldItalic",
        "max_font_size": 16,
        "min_font_size": 10,
        "max_width": 86,
        "color": MAROON_HEX,
    },
    # Line 3 center: specific event name (e.g., HACKATHON, CODE SPRINT)
    "event_name": {
        "x": CENTER_X,
        "y": 244,
        "font": "Helvetica-Bold",
        "max_font_size": 22,
        "min_font_size": 12,
        "max_width": 560,
        "color": NAVY_HEX,
    },
    # Line 4 center: event organizer / fest description
    "fest_line": {
        "x": CENTER_X,
        "y": 211,
        "font": "Helvetica",
        "max_font_size": 12,
        "min_font_size": 9,
        "max_width": 660,
        "color": TEXT_DARK_HEX,
    },
    # Footer: certificate ID & verify URL (centered cleanly on white area!)
    "footer_id": {
        "x": 360,
        "y": 24,
        "font": "Helvetica",
        "max_font_size": 8,
        "min_font_size": 7,
        "max_width": 220,
        "color": TEXT_MUTED_HEX,
    },
    "footer_verify": {
        "x": 610,
        "y": 24,
        "font": "Helvetica",
        "max_font_size": 8,
        "min_font_size": 7,
        "max_width": 320,
        "color": TEXT_MUTED_HEX,
    },
}

WINNER_EVENT_COLOR = GOLD_HEX


def resolve_template_path(event_id: str, is_winner: bool) -> Path:
    """
    Use a custom template per event if present at:
      backend/assets/templates/<event_id>_winner.png
      backend/assets/templates/<event_id>_participation.png
    Otherwise fall back cleanly to the default TGPCET white/blue template.
    """
    suffix = "winner" if is_winner else "participation"
    slug = "".join(ch for ch in str(event_id or "").lower() if ch.isalnum() or ch in "-_")
    if slug:
        candidate = TEMPLATES_DIR / f"{slug}_{suffix}.png"
        if candidate.exists():
            return candidate
    return WINNER_TEMPLATE if is_winner else PARTICIPATION_TEMPLATE
