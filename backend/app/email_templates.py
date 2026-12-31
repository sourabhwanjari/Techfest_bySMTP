"""
Professional white & royal-blue HTML email templates for Techkruti (TGPCET, Nagpur).

All user-supplied values are passed through html.escape() so names or
team names containing < > & characters cannot inject HTML into emails.
"""

import html
from typing import Dict, List, Tuple

from app.config import Settings, get_settings
from app.schemas import EventOut


def _esc(value: str) -> str:
    """Safely escape text for HTML insertion."""
    return html.escape(str(value or ""), quote=True)


def _wrap_layout(title: str, subtitle: str, body_html: str, settings: Settings) -> str:
    """Clean white & royal-blue institutional HTML shell matching the website and certificates."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(title)}</title>
</head>
<body style="margin:0;padding:0;background-color:#f8fafc;font-family:Arial,Helvetica,sans-serif;color:#1e293b;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f8fafc;padding:28px 14px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background-color:#ffffff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;">
          <tr>
            <td style="padding:24px 28px;background-color:#0f3d6e;color:#ffffff;">
              <p style="margin:0;font-size:11px;letter-spacing:1.4px;text-transform:uppercase;color:#bfdbfe;font-weight:bold;">
                {_esc(settings.fest_name)} &bull; {_esc(settings.college_name)}
              </p>
              <h1 style="margin:8px 0 0 0;font-size:22px;color:#ffffff;">{_esc(title)}</h1>
              <p style="margin:6px 0 0 0;font-size:13px;color:#e0f2fe;">{_esc(subtitle)}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:26px 28px;font-size:14px;line-height:1.65;color:#1e293b;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="padding:18px 28px;border-top:1px solid #e2e8f0;background-color:#f8fafc;font-size:12px;color:#475569;">
              <p style="margin:0;color:#0f3d6e;font-weight:bold;">{_esc(settings.organiser_name)}</p>
              <p style="margin:4px 0 0 0;">{_esc(settings.fest_name)} &mdash; {_esc(settings.college_name)}</p>
              <p style="margin:4px 0 0 0;">Contact: {_esc(settings.organiser_contact)}</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_confirmation_email(
    recipient: Dict[str, str],
    team_record: Dict[str, str],
    all_members: List[Dict[str, str]],
    event: EventOut,
    settings: Settings | None = None,
) -> Tuple[str, str]:
    cfg = settings or get_settings()
    subject = f"[{cfg.fest_name}] Registration Confirmed: {event.name} ({team_record['team_id']})"

    member_rows = ""
    for member in all_members:
        role = "Leader" if str(member.get("is_leader", "")).lower() == "yes" else "Member"
        member_rows += (
            f"<tr>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #e2e8f0;color:#0f172a;'>{_esc(member.get('name', ''))}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #e2e8f0;color:#475569;'>{_esc(member.get('email', ''))}</td>"
            f"<td style='padding:8px 10px;border-bottom:1px solid #e2e8f0;color:#0f3d6e;font-weight:bold;'>{role}</td>"
            f"</tr>"
        )

    body_html = f"""
      <p style="margin:0 0 14px 0;">Hi <strong>{_esc(recipient.get('name', 'Participant'))}</strong>,</p>
      <p style="margin:0 0 18px 0;">
        Your team <strong>{_esc(team_record.get('team_name', ''))}</strong> is officially registered
        for <strong>{_esc(event.name)}</strong>! Please save your Team ID below and show it at the check-in desk.
      </p>

      <div style="margin:18px 0;padding:16px;border-radius:10px;background-color:#eff6ff;border:1px solid #bfdbfe;text-align:center;">
        <p style="margin:0;font-size:11px;text-transform:uppercase;letter-spacing:1.2px;color:#475569;">Your Team ID</p>
        <p style="margin:6px 0 0 0;font-size:24px;font-weight:bold;letter-spacing:1.5px;color:#0f3d6e;">
          {_esc(team_record.get('team_id', ''))}
        </p>
      </div>

      <h2 style="margin:22px 0 8px 0;font-size:15px;color:#0f3d6e;">Event Details</h2>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="font-size:13px;background-color:#f8fafc;border-radius:10px;border:1px solid #e2e8f0;">
        <tr><td style="padding:8px 12px;color:#64748b;width:110px;">Event</td><td style="padding:8px 12px;color:#0f172a;font-weight:bold;">{_esc(event.name)}</td></tr>
        <tr><td style="padding:8px 12px;color:#64748b;">Date</td><td style="padding:8px 12px;color:#1e293b;">{_esc(event.date)}</td></tr>
        <tr><td style="padding:8px 12px;color:#64748b;">Time</td><td style="padding:8px 12px;color:#1e293b;">{_esc(event.time)}</td></tr>
        <tr><td style="padding:8px 12px;color:#64748b;">Venue</td><td style="padding:8px 12px;color:#1e293b;">{_esc(event.venue)}</td></tr>
      </table>

      <h2 style="margin:22px 0 8px 0;font-size:15px;color:#0f3d6e;">Team Members</h2>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="font-size:13px;border-collapse:collapse;background-color:#f8fafc;border-radius:10px;overflow:hidden;border:1px solid #e2e8f0;">
        <thead>
          <tr style="background-color:#eff6ff;text-align:left;">
            <th style="padding:8px 10px;color:#0f3d6e;font-weight:bold;">Name</th>
            <th style="padding:8px 10px;color:#0f3d6e;font-weight:bold;">Email</th>
            <th style="padding:8px 10px;color:#0f3d6e;font-weight:bold;">Role</th>
          </tr>
        </thead>
        <tbody>{member_rows}</tbody>
      </table>

      <p style="margin:20px 0 0 0;font-size:13px;color:#475569;">
        We will send event-day guidelines and reporting instructions closer to the event. See you at {_esc(cfg.fest_name)}!
      </p>
    """
    html_body = _wrap_layout(
        title="Registration Confirmed",
        subtitle=f"{event.name} • Team {team_record.get('team_name', '')}",
        body_html=body_html,
        settings=cfg,
    )
    return subject, html_body


def render_guidelines_email(
    recipient_name: str,
    event: EventOut,
    settings: Settings | None = None,
) -> Tuple[str, str]:
    cfg = settings or get_settings()
    subject = f"[{cfg.fest_name}] Event-Day Guidelines: {event.name}"

    rules_html = _esc(event.rules or "Follow standard event rules announced by the judges.").replace(
        "\n", "<br/>"
    )
    instructions_html = _esc(
        event.instructions or "Carry your college ID card and report on time."
    ).replace("\n", "<br/>")

    body_html = f"""
      <p style="margin:0 0 14px 0;">Hi <strong>{_esc(recipient_name)}</strong>,</p>
      <p style="margin:0 0 18px 0;">
        Here are the official event-day guidelines for <strong>{_esc(event.name)}</strong> at
        <strong>{_esc(cfg.fest_name)}</strong>. Please read them carefully before arriving.
      </p>

      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="font-size:13px;background-color:#f8fafc;border-radius:10px;border:1px solid #e2e8f0;">
        <tr><td style="padding:8px 12px;color:#64748b;width:130px;">Date</td><td style="padding:8px 12px;color:#1e293b;">{_esc(event.date)}</td></tr>
        <tr><td style="padding:8px 12px;color:#64748b;">Reporting Time</td><td style="padding:8px 12px;color:#0f3d6e;font-weight:bold;">{_esc(event.time)}</td></tr>
        <tr><td style="padding:8px 12px;color:#64748b;">Venue</td><td style="padding:8px 12px;color:#1e293b;">{_esc(event.venue)}</td></tr>
      </table>

      <h2 style="margin:22px 0 8px 0;font-size:15px;color:#0f3d6e;">Rules</h2>
      <div style="padding:14px;background-color:#f8fafc;border-radius:10px;border:1px solid #e2e8f0;font-size:13px;">
        {rules_html}
      </div>

      <h2 style="margin:22px 0 8px 0;font-size:15px;color:#0f3d6e;">Instructions</h2>
      <div style="padding:14px;background-color:#f8fafc;border-radius:10px;border:1px solid #e2e8f0;font-size:13px;">
        {instructions_html}
      </div>

      <p style="margin:20px 0 0 0;font-size:13px;color:#475569;">
        All the best! Reach out to us if you have any questions before reporting.
      </p>
    """
    html_body = _wrap_layout(
        title="Event-Day Guidelines",
        subtitle=f"{event.name} • {event.venue}",
        body_html=body_html,
        settings=cfg,
    )
    return subject, html_body


def render_certificate_email(
    recipient_name: str,
    event: EventOut,
    position: str = "",
    settings: Settings | None = None,
) -> Tuple[str, str]:
    cfg = settings or get_settings()
    clean_pos = position.strip()
    is_winner = bool(clean_pos)

    if is_winner:
        subject = f"[{cfg.fest_name}] Congratulations! Winner Certificate - {event.name}"
        intro = (
            f"Congratulations on securing <strong>{_esc(clean_pos)}</strong> rank in "
            f"<strong>{_esc(event.name)}</strong> at <strong>{_esc(cfg.fest_name)}</strong>!"
        )
        title = "Certificate of Appreciation"
    else:
        subject = f"[{cfg.fest_name}] Your Participation Certificate - {event.name}"
        intro = (
            f"Thank you for participating in <strong>{_esc(event.name)}</strong> at "
            f"<strong>{_esc(cfg.fest_name)}</strong>!"
        )
        title = "Certificate of Participation"

    box_bg = "#fef3c7" if is_winner else "#eff6ff"
    box_border = "#f59e0b" if is_winner else "#bfdbfe"

    body_html = f"""
      <p style="margin:0 0 14px 0;">Hi <strong>{_esc(recipient_name)}</strong>,</p>
      <p style="margin:0 0 16px 0;">{intro}</p>
      <p style="margin:0 0 18px 0;">
        Your official PDF certificate is attached to this email. We hope you enjoyed competing
        and learning with us at {_esc(cfg.college_name)}.
      </p>
      <div style="padding:14px;border-radius:10px;background-color:{box_bg};border:1px solid {box_border};font-size:13px;color:#1e293b;">
        Event: <strong>{_esc(event.name)}</strong><br/>
        Date: {_esc(event.date)}<br/>
        {f"Rank: <strong style='color:#9b2c2c;'>{_esc(clean_pos)}</strong>" if is_winner else "Award: <strong>Certificate of Participation</strong>"}
      </div>
    """
    html_body = _wrap_layout(
        title=title,
        subtitle=f"{event.name} • {cfg.college_name}",
        body_html=body_html,
        settings=cfg,
    )
    return subject, html_body
