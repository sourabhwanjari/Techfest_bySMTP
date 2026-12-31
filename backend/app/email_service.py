"""
Unified email service supporting three modes via EMAIL_MODE:
- console   : prints email details to terminal (default for local dev)
- smtp      : sends via standard SMTP with TLS (e.g., Gmail App Password)
- gmail_api : sends via Gmail REST API with OAuth2 env vars (best for Render)

Key guarantees:
1. A failed email NEVER cancels a registration.
2. Background sends pace at ~1 email/second.
3. Every attempt is logged in the Google Sheets EmailLog tab.
4. Before sending, anyone already logged as "sent" for (member_id, event_id, mail_type)
   is skipped so double-clicks and resumed runs are completely safe.
"""

import asyncio
import base64
import logging
import smtplib
from email.message import EmailMessage
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.config import Settings, get_settings
from app.email_templates import render_confirmation_email
from app.schemas import EventOut
from app.sheets_service import sheets_service

logger = logging.getLogger(__name__)

# Optional attachment tuple: (filename, file_bytes, mime_type)
Attachment = Tuple[str, bytes, str]


def _build_mime_message(
    to_email: str,
    subject: str,
    html_body: str,
    from_name: str,
    from_email: str,
    attachment: Optional[Attachment] = None,
) -> EmailMessage:
    """Create a MIME message with HTML body and optional PDF attachment."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"{from_name} <{from_email}>" if from_name else from_email
    msg["To"] = to_email
    msg.set_content(
        "This email contains HTML content. Please view it in an HTML-compatible email client."
    )
    msg.add_alternative(html_body, subtype="html")

    if attachment is not None:
        filename, data, mime_type = attachment
        maintype, subtype = mime_type.split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)

    return msg


def _send_via_console(
    to_email: str,
    subject: str,
    html_body: str,
    attachment: Optional[Attachment] = None,
) -> None:
    """Pretty-print emails to logs during local development."""
    attachment_info = (
        f"{attachment[0]} ({len(attachment[1])} bytes)" if attachment else "None"
    )
    logger.info(
        "\n"
        "==================== [EMAIL_MODE=console] ====================\n"
        "To         : %s\n"
        "Subject    : %s\n"
        "Attachment : %s\n"
        "HTML Size  : %d chars\n"
        "==============================================================",
        to_email,
        subject,
        attachment_info,
        len(html_body),
    )


def _send_via_smtp(
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    attachment: Optional[Attachment] = None,
) -> None:
    """
    Send email over SMTP.
    - Port 465 uses implicit SSL (SMTP_SSL).
    - Port 587 (default for Gmail) uses STARTTLS.
    - Spaces inside Gmail App Passwords are stripped automatically.
    """
    from_email = (settings.smtp_from_email or settings.smtp_user).strip()
    smtp_user = settings.smtp_user.strip()
    smtp_password = settings.smtp_password.replace(" ", "").strip()

    if not from_email or not smtp_user or not smtp_password:
        raise RuntimeError(
            "SMTP mode requires SMTP_USER and SMTP_PASSWORD (use a Gmail App Password) "
            "in backend/.env."
        )

    msg = _build_mime_message(
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        from_name=settings.from_name,
        from_email=from_email,
        attachment=attachment,
    )

    try:
        if int(settings.smtp_port) == 465:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise RuntimeError(
            "SMTP login failed. For Gmail, enable 2-Step Verification and use a "
            "16-character App Password (not your normal Gmail password) in SMTP_PASSWORD."
        ) from exc


def _send_via_gmail_api(
    settings: Settings,
    to_email: str,
    subject: str,
    html_body: str,
    attachment: Optional[Attachment] = None,
) -> None:
    """Send email via the Gmail REST API using OAuth2 refresh token env vars."""
    if not (
        settings.gmail_client_id
        and settings.gmail_client_secret
        and settings.gmail_refresh_token
        and settings.gmail_sender
    ):
        raise RuntimeError(
            "gmail_api mode requires GMAIL_SENDER, GMAIL_CLIENT_ID, "
            "GMAIL_CLIENT_SECRET, and GMAIL_REFRESH_TOKEN in .env."
        )

    creds = Credentials(
        token=None,
        refresh_token=settings.gmail_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.gmail_client_id,
        client_secret=settings.gmail_client_secret,
        scopes=["https://www.googleapis.com/auth/gmail.send"],
    )

    msg = _build_mime_message(
        to_email=to_email,
        subject=subject,
        html_body=html_body,
        from_name=settings.from_name,
        from_email=settings.gmail_sender,
        attachment=attachment,
    )
    raw_message = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")

    # cache_discovery=False avoids writing discovery cache files on disk
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    service.users().messages().send(userId="me", body={"raw": raw_message}).execute()


def send_email(
    to_email: str,
    subject: str,
    html_body: str,
    attachment: Optional[Attachment] = None,
    settings: Optional[Settings] = None,
) -> None:
    """Send one email using the mode selected by EMAIL_MODE."""
    cfg = settings or get_settings()
    mode = cfg.email_mode.strip().lower()

    if mode == "console":
        _send_via_console(to_email, subject, html_body, attachment)
    elif mode == "smtp":
        _send_via_smtp(cfg, to_email, subject, html_body, attachment)
    elif mode == "gmail_api":
        _send_via_gmail_api(cfg, to_email, subject, html_body, attachment)
    else:
        raise ValueError(
            f"Unsupported EMAIL_MODE '{cfg.email_mode}'. Use: console, smtp, or gmail_api."
        )


def get_sent_member_ids(event_id: str, mail_type: str) -> Set[str]:
    """Return member_ids already logged as 'sent' for this event & mail_type."""
    target_event = event_id.strip()
    target_type = mail_type.strip().lower()
    sent: Set[str] = set()
    for log in sheets_service.get_email_logs():
        if (
            log.get("event_id", "").strip() == target_event
            and log.get("mail_type", "").strip().lower() == target_type
            and log.get("status", "").strip().lower() == "sent"
        ):
            member_id = log.get("member_id", "").strip()
            if member_id:
                sent.add(member_id)
    return sent


def get_failed_member_ids(event_id: str, mail_type: str) -> Set[str]:
    """
    Return member_ids whose latest attempt failed and who have never been sent.
    """
    target_event = event_id.strip()
    target_type = mail_type.strip().lower()
    sent_ids: Set[str] = set()
    latest_status: Dict[str, str] = {}

    for log in sheets_service.get_email_logs():
        if (
            log.get("event_id", "").strip() != target_event
            or log.get("mail_type", "").strip().lower() != target_type
        ):
            continue
        member_id = log.get("member_id", "").strip()
        if not member_id:
            continue
        status = log.get("status", "").strip().lower()
        latest_status[member_id] = status
        if status == "sent":
            sent_ids.add(member_id)

    return {
        mid
        for mid, status in latest_status.items()
        if status == "failed" and mid not in sent_ids
    }


def compute_email_stats(
    event_id: str,
    mail_type: str,
    eligible_member_ids: Iterable[str],
) -> Dict[str, int]:
    """Count sent, failed, and pending among eligible members for one event & mail_type."""
    eligible = {mid.strip() for mid in eligible_member_ids if mid and mid.strip()}
    sent_ids = get_sent_member_ids(event_id, mail_type) & eligible
    failed_ids = get_failed_member_ids(event_id, mail_type) & eligible
    pending_count = len(eligible - sent_ids - failed_ids)
    return {
        "total": len(eligible),
        "sent": len(sent_ids),
        "failed": len(failed_ids),
        "pending": pending_count,
    }


def _safe_log_attempt(
    member_id: str,
    event_id: str,
    mail_type: str,
    status: str,
    error: str = "",
) -> None:
    """Write to EmailLog without letting a logging error crash background jobs."""
    try:
        sheets_service.append_email_log(
            member_id=member_id,
            event_id=event_id,
            mail_type=mail_type,
            status=status,
            error=error,
        )
    except Exception:
        logger.exception("Failed to write EmailLog entry for member %s", member_id)


async def send_bulk_emails_background(
    event_id: str,
    mail_type: str,
    members: List[Dict[str, str]],
    build_message: Callable[[Dict[str, str]], Tuple[str, str, Optional[Attachment]]],
    delay_seconds: float = 1.0,
    daily_limit: Optional[int] = None,
) -> Dict[str, int]:
    """
    Send emails individually to members in the background (~1 email/sec).

    - No CC and no BCC headers ever set (strictly To: <member_email>).
    - Skips any member already logged as 'sent' for (event_id, mail_type).
    - Respects daily_limit (counts today's sent EmailLog entries and stops cleanly).
    - Catches per-recipient errors so one failure never stops the rest.
    - Logs every attempt to Google Sheets EmailLog.
    """
    summary = {"sent": 0, "failed": 0, "skipped": 0, "deferred_limit": 0}
    try:
        already_sent = get_sent_member_ids(event_id, mail_type)
    except Exception:
        logger.exception("Could not read EmailLog before sending; proceeding cautiously.")
        already_sent = set()

    sent_today = 0
    if daily_limit is not None:
        try:
            sent_today = sheets_service.count_emails_sent_today_utc()
        except Exception:
            sent_today = 0

    for index, member in enumerate(members):
        member_id = member.get("member_id", "").strip()
        to_email = member.get("email", "").strip()

        if member_id in already_sent:
            summary["skipped"] += 1
            continue

        if daily_limit is not None and sent_today >= daily_limit:
            summary["deferred_limit"] += 1
            logger.warning(
                "Daily email limit (%d) reached; deferring member %s for resume later.",
                daily_limit,
                member_id,
            )
            continue

        try:
            subject, html_body, attachment = build_message(member)
            send_email(to_email, subject, html_body, attachment=attachment)
            _safe_log_attempt(member_id, event_id, mail_type, "sent")
            already_sent.add(member_id)
            sent_today += 1
            summary["sent"] += 1
        except Exception as exc:
            logger.exception("Email failed for member %s (%s)", member_id, to_email)
            _safe_log_attempt(member_id, event_id, mail_type, "failed", str(exc))
            summary["failed"] += 1

        if delay_seconds > 0 and index < len(members) - 1:
            await asyncio.sleep(delay_seconds)

    logger.info(
        "Background mail batch finished | event=%s type=%s summary=%s",
        event_id,
        mail_type,
        summary,
    )
    return summary


async def send_confirmation_emails_background(
    team_record: Dict[str, str],
    member_records: List[Dict[str, str]],
    event: EventOut,
    delay_seconds: float = 1.0,
) -> Dict[str, int]:
    """
    Send registration confirmation email in the background.

    When CONFIRMATION_LEADER_ONLY=true (default), sends ONLY to the Team Leader
    (member with is_leader='yes'), while still listing all team members inside the email.
    """
    cfg = get_settings()
    if cfg.confirmation_leader_only:
        leaders = [
            m for m in member_records if str(m.get("is_leader", "")).strip().lower() == "yes"
        ]
        recipients = leaders[:1] if leaders else member_records[:1]
    else:
        recipients = member_records

    return await send_bulk_emails_background(
        event_id=event.event_id,
        mail_type="confirmation",
        members=recipients,
        build_message=lambda member: (
            *render_confirmation_email(
                recipient=member,
                team_record=team_record,
                all_members=member_records,
                event=event,
            ),
            None,
        ),
        delay_seconds=delay_seconds,
    )
