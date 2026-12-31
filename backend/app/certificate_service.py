"""
In-memory PDF certificate generator using ReportLab over the white TGPCET PNG template.

Key rules:
1. Generates PDFs completely in memory (io.BytesIO) — zero server disk writes.
2. Fills participant's FULL NAME, COLLEGE NAME, EVENT NAME (specific to that event),
   and RANK (First/Second/Third for winners) onto crisp underlined blanks.
3. Auto-shrinks long names and long college names so text never overflows.
4. Supports both single-member PDFs and multi-page A4 landscape team winner PDFs.
"""

import io
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from app.certificate_config import (
    CENTER_X,
    GOLD_HEX,
    NAVY_HEX,
    PAGE_HEIGHT,
    PAGE_WIDTH,
    TEXT_DARK_HEX,
    TEXT_FIELDS,
    TEXT_MUTED_HEX,
    resolve_template_path,
)


def fit_font_size(
    text: str,
    font_name: str,
    max_font_size: int,
    min_font_size: int,
    max_width: float,
) -> int:
    """Shrink font size step-by-step until `text` fits cleanly within `max_width`."""
    size = max_font_size
    while size > min_font_size:
        if stringWidth(text, font_name, size) <= max_width:
            return size
        size -= 1
    return min_font_size


def _draw_fitted_centered(
    pdf: canvas.Canvas,
    text: str,
    field_cfg: dict,
    color_override: str | None = None,
) -> int:
    clean_text = " ".join(str(text or "").strip().split())
    if not clean_text:
        return 0
    font_name = field_cfg["font"]
    size = fit_font_size(
        clean_text,
        font_name=font_name,
        max_font_size=field_cfg["max_font_size"],
        min_font_size=field_cfg["min_font_size"],
        max_width=field_cfg["max_width"],
    )
    pdf.setFont(font_name, size)
    pdf.setFillColor(HexColor(color_override or field_cfg["color"]))
    pdf.drawCentredString(field_cfg["x"], field_cfg["y"], clean_text)
    return size


def _safe_filename_part(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in str(text or "").strip())
    return "_".join(part for part in cleaned.split("_") if part) or "certificate"


def build_certificate_filename(participant_name: str, event_name: str, is_winner: bool) -> str:
    kind = "Winner" if is_winner else "Participation"
    return (
        f"Techkruti_{kind}_{_safe_filename_part(event_name)}_"
        f"{_safe_filename_part(participant_name)}.pdf"
    )


def _draw_certificate_page(
    pdf: canvas.Canvas,
    participant_name: str,
    event_name: str,
    date_text: str,
    member_id: str,
    college: str = "",
    team_name: str = "",
    position: str = "",
    event_id: str = "",
    certificate_id: str = "",
    verify_url: str = "",
    template_override: Path | None = None,
) -> None:
    """Draw one TGPCET-style white & blue A4 landscape certificate page."""
    clean_position = str(position or "").strip()
    is_winner = bool(clean_position)
    clean_college = " ".join(str(college or "").strip().split()) or "TGPCET, Nagpur"
    clean_event = " ".join(str(event_name or "").strip().split()).upper()

    template_path = template_override or resolve_template_path(event_id, is_winner)
    if not template_path.exists():
        raise FileNotFoundError(
            f"Certificate template not found: {template_path}. "
            "Run `python scripts/generate_templates.py` or add your PNG templates."
        )

    # Full-bleed white/blue background template
    pdf.drawImage(
        ImageReader(str(template_path)),
        0,
        0,
        width=PAGE_WIDTH,
        height=PAGE_HEIGHT,
        preserveAspectRatio=False,
        mask="auto",
    )

    # ---- Line 1: "This is to certify that Mr. / Ms. _______________ of" ----
    pdf.setStrokeColor(HexColor(TEXT_DARK_HEX))
    pdf.setLineWidth(1.0)
    pdf.setFillColor(HexColor(TEXT_DARK_HEX))
    pdf.setFont("Helvetica", 13)
    pdf.drawString(118, 336, "This is to certify that Mr. / Ms.")
    pdf.line(352, 335, 698, 335)
    pdf.drawString(706, 336, "of")

    # Fill participant's FULL NAME on line 1 blank
    _draw_fitted_centered(pdf, participant_name, TEXT_FIELDS["participant_name"])

    # ---- Line 2: College blank + Participation / Winner Rank ----
    if is_winner:
        pdf.setFont("Helvetica", 13)
        pdf.setFillColor(HexColor(TEXT_DARK_HEX))
        pdf.line(118, 293, 376, 293)
        pdf.drawString(384, 294, "institute has achieved")
        pdf.line(548, 293, 648, 293)
        pdf.drawString(656, 294, "rank in")

        _draw_fitted_centered(pdf, clean_college, TEXT_FIELDS["college_winner"])
        _draw_fitted_centered(pdf, clean_position, TEXT_FIELDS["rank"])
    else:
        pdf.setFont("Helvetica", 13)
        pdf.setFillColor(HexColor(TEXT_DARK_HEX))
        pdf.line(118, 293, 448, 293)
        pdf.drawString(458, 294, "institute has actively participated in")

        _draw_fitted_centered(pdf, clean_college, TEXT_FIELDS["college_participation"])

    # ---- Line 3: Event-specific pill banner with bold EVENT NAME ----
    pill_bg = HexColor("#FEF3C7") if is_winner else HexColor("#EFF6FF")
    pill_border = HexColor("#F59E0B") if is_winner else HexColor("#93C5FD")
    pdf.setFillColor(pill_bg)
    pdf.setStrokeColor(pill_border)
    pdf.setLineWidth(1.0)
    pdf.roundRect(CENTER_X - 255, 232, 510, 38, 8, stroke=1, fill=1)

    _draw_fitted_centered(
        pdf,
        clean_event,
        TEXT_FIELDS["event_name"],
        color_override=GOLD_HEX if is_winner else NAVY_HEX,
    )

    # ---- Line 4 & 5: Event/Fest organizer details ----
    fest_bits = []
    if is_winner and team_name.strip():
        fest_bits.append(f"Team: {team_name.strip()}  |")
    fest_bits.append("in National Level TECHKRUTI 2027 organized by Department of CSE (Data Science)")
    _draw_fitted_centered(pdf, " ".join(fest_bits), TEXT_FIELDS["fest_line"])

    date_display = date_text.strip() if date_text and date_text.strip() else "12/03/2027"
    pdf.setFont("Helvetica", 11.5)
    pdf.setFillColor(HexColor(TEXT_DARK_HEX))
    pdf.drawCentredString(CENTER_X, 189, f"on {date_display} at TGPCET, Nagpur.")
    pdf.setFillColor(HexColor(TEXT_MUTED_HEX))
    pdf.drawCentredString(CENTER_X, 168, "We wish him/her all the best for his/her future endeavors.")

    # ---- Footer metadata: Certificate ID + verification link ----
    display_id = certificate_id.strip() or member_id
    if display_id:
        _draw_fitted_centered(pdf, f"Certificate ID: {display_id}", TEXT_FIELDS["footer_id"])
    if verify_url:
        _draw_fitted_centered(pdf, f"Verify: {verify_url}", TEXT_FIELDS["footer_verify"])


def generate_certificate_pdf(
    participant_name: str,
    event_name: str,
    date_text: str,
    member_id: str,
    college: str = "",
    team_name: str = "",
    position: str = "",
    event_id: str = "",
    certificate_id: str = "",
    verify_url: str = "",
    template_override: Path | None = None,
) -> bytes:
    """Generate a single-page A4 landscape PDF certificate in memory."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT))
    pdf.setTitle(f"Techkruti Certificate - {participant_name}")
    _draw_certificate_page(
        pdf,
        participant_name=participant_name,
        event_name=event_name,
        date_text=date_text,
        member_id=member_id,
        college=college,
        team_name=team_name,
        position=position,
        event_id=event_id,
        certificate_id=certificate_id,
        verify_url=verify_url,
        template_override=template_override,
    )
    pdf.showPage()
    pdf.save()
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def generate_team_certificates_pdf(entries: list[dict], title: str = "Team Winner Certificates") -> bytes:
    """Generate one multi-page A4 landscape PDF containing certificates for a whole team."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT))
    pdf.setTitle(title)
    for item in entries:
        _draw_certificate_page(pdf, **item)
        pdf.showPage()
    pdf.save()
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
