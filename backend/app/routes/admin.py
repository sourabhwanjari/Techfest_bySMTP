"""
Hardened Admin Dashboard & E-Certificate endpoints.

Every admin endpoint enforces:
- HttpOnly server-side session cookie (30-min idle expiry)
- X-CSRF-Token header on state-changing methods (POST/PATCH/PUT/DELETE)
- Bcrypt password hash verification (no default password)
- 5 wrong login attempts -> 15-min lockout (423 Locked)
- AuditLog recording for security-sensitive actions
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from fastapi.responses import Response as RawResponse

from app.auth import (
    AdminSession,
    check_login_lockout,
    clear_login_failures,
    create_admin_session,
    destroy_admin_session,
    record_login_failure,
    require_admin,
    require_admin_csrf,
    verify_admin_password,
)
from app.cert_send_tokens import (
    compute_recipient_list_hash,
    consume_token,
    create_confirmation_token,
    get_token,
    is_jti_used_in_audit,
)
from app.certificate_service import (
    build_certificate_filename,
    generate_certificate_pdf,
    generate_team_certificates_pdf,
)
from app.config import get_settings
from app.email_service import (
    compute_email_stats,
    get_failed_member_ids,
    get_sent_member_ids,
    send_bulk_emails_background,
    send_confirmation_emails_background,
    send_email,
)
from app.email_templates import (
    render_certificate_email,
    render_confirmation_email,
    render_guidelines_email,
)
from app.limiter import limiter
from app.schemas import (
    AdminLoginIn,
    AdminLoginOut,
    ConfirmSendIn,
    EventResultsIn,
    MemberUpdateIn,
    PaymentDecisionIn,
    PrepareSendIn,
    RetryFailedIn,
    TestEmailIn,
    UnlockResultsIn,
)
from app.sheets_service import sheets_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin", tags=["admin"])
settings = get_settings()

RANK_LABELS = ("First", "Second", "Third")


def _safe_audit(action: str, actor: str = "admin", event_id: str = "", details: str = "") -> None:
    try:
        sheets_service.append_audit_log(action=action, actor=actor, event_id=event_id, details=details)
    except Exception:
        logger.exception("Failed to write AuditLog entry (%s)", action)


def _get_event_or_404(event_id: str):
    event = sheets_service.get_event_by_id(event_id)
    if event is None:
        raise HTTPException(status_code=404, detail=f"Event '{event_id}' not found.")
    return event


def _team_rank_map(result_row: Dict[str, str]) -> Dict[str, str]:
    """Return {team_id: 'First'|'Second'|'Third'} from the Results row."""
    mapping: Dict[str, str] = {}
    for col, label in [
        ("first_team_id", "First"),
        ("second_team_id", "Second"),
        ("third_team_id", "Third"),
    ]:
        tid = result_row.get(col, "").strip()
        if tid:
            mapping[tid] = label
    return mapping


def _compute_certificate_recipients(
    event_id: str,
    cert_type: str,
    mode: str = "pending",
) -> Tuple[List[Dict[str, str]], int, int, int]:
    """
    Build the exact eligible recipient list for `participation` or `winner`.
    Returns: (recipients, skipped_already_sent, sent_today, daily_remaining)
    """
    cfg = get_settings()
    mail_type = "certificate_winner" if cert_type == "winner" else "certificate_participation"
    result_row = sheets_service.get_event_result(event_id)
    rank_map = _team_rank_map(result_row)
    ranked_team_ids = set(rank_map.keys())

    teams = {
        t.get("team_id", "").strip(): t
        for t in sheets_service.get_all_teams()
        if t.get("event_id", "").strip() == event_id
    }
    members = [
        m for m in sheets_service.get_all_members() if m.get("event_id", "").strip() == event_id
    ]

    eligible: List[Dict[str, str]] = []
    for m in members:
        tid = m.get("team_id", "").strip()
        team = teams.get(tid, {})
        team_name = team.get("team_name", "")
        payment_status = (team.get("payment_status", "verified") or "verified").strip().lower()
        attended = m.get("attended", "").strip().lower() == "yes"

        if cert_type == "winner":
            if tid in ranked_team_ids:
                eligible.append(
                    {
                        **m,
                        "team_name": team_name,
                        "rank": rank_map[tid],
                    }
                )
        else:
            # Participation: attended=yes AND payment verified (free is verified) AND NOT a winner
            if attended and payment_status == "verified" and tid not in ranked_team_ids:
                eligible.append(
                    {
                        **m,
                        "team_name": team_name,
                        "rank": "",
                    }
                )

    already_sent = get_sent_member_ids(event_id, mail_type)
    failed_ids = get_failed_member_ids(event_id, mail_type)

    if mode == "retry_failed":
        candidates = [
            m
            for m in eligible
            if m.get("member_id", "").strip() in failed_ids
            and m.get("member_id", "").strip() not in already_sent
        ]
        skipped = len([m for m in eligible if m.get("member_id", "").strip() in already_sent])
    else:
        candidates = [m for m in eligible if m.get("member_id", "").strip() not in already_sent]
        skipped = len(eligible) - len(candidates)

    sent_today = sheets_service.count_emails_sent_today_utc()
    daily_remaining = max(0, cfg.daily_email_limit - sent_today)
    # Trim batch cleanly to respect daily email quota; remainder stays pending for resume!
    trimmed = candidates[:daily_remaining] if daily_remaining < len(candidates) else candidates
    return trimmed, skipped, sent_today, daily_remaining


def _build_certificate_pdf_entry(member: Dict[str, str], event, team_name: str, rank: str = "", ensure_id: bool = True) -> dict:
    member_id = member.get("member_id", "").strip()
    cert_id = member.get("certificate_id", "").strip()
    if ensure_id and member_id and not cert_id:
        cert_id = sheets_service.ensure_certificate_id(member_id)

    base_url = get_settings().frontend_public_url.rstrip("/")
    verify_url = f"{base_url}/verify/{cert_id}" if cert_id else ""
    return {
        "participant_name": member.get("name", "Participant"),
        "event_name": event.name,
        "date_text": event.date,
        "member_id": member_id,
        "college": member.get("college", ""),
        "team_name": team_name,
        "position": rank,
        "event_id": event.event_id,
        "certificate_id": cert_id,
        "verify_url": verify_url,
    }


def _build_certificate_message(member: Dict[str, str], event, team_name: str, rank: str = "", ensure_id: bool = True):
    entry = _build_certificate_pdf_entry(member, event, team_name, rank=rank, ensure_id=ensure_id)
    pdf_bytes = generate_certificate_pdf(**entry)
    is_winner = bool(rank.strip())
    filename = build_certificate_filename(entry["participant_name"], event.name, is_winner=is_winner)
    subject, html_body = render_certificate_email(
        recipient_name=entry["participant_name"],
        event=event,
        position=rank,
    )
    return subject, html_body, (filename, pdf_bytes, "application/pdf")


# ------------------------------------------------------------------
# Session & Authentication
# ------------------------------------------------------------------
@router.post("/login", response_model=AdminLoginOut)
@limiter.limit(settings.login_rate_limit)
def admin_login(request: Request, response: Response, payload: AdminLoginIn) -> AdminLoginOut:
    """Authenticate via bcrypt hash, enforce 5-attempt/15-min lockout, set HttpOnly cookie."""
    check_login_lockout(request)

    try:
        ok = verify_admin_password(payload.password)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not ok:
        just_locked = record_login_failure(request)
        if just_locked:
            _safe_audit("login_locked", details="Locked for 15 min after 5 failed attempts")
            raise HTTPException(
                status_code=423,
                detail="Too many failed login attempts. Account locked for 15 minutes.",
            )
        _safe_audit("login_failed", details="Invalid admin password")
        raise HTTPException(status_code=401, detail="Invalid admin password.")

    clear_login_failures(request)
    session = create_admin_session(response)
    _safe_audit("login_success", actor=session.actor)
    return AdminLoginOut(
        authenticated=True,
        csrf_token=session.csrf_token,
        idle_minutes=get_settings().session_idle_minutes,
        admin_email=get_settings().admin_email,
    )


@router.post("/logout")
def admin_logout(
    request: Request,
    response: Response,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, str]:
    destroy_admin_session(request, response)
    _safe_audit("logout", actor=session.actor)
    return {"status": "logged_out"}


@router.get("/me", response_model=AdminLoginOut)
def admin_me(session: AdminSession = Depends(require_admin)) -> AdminLoginOut:
    """Verify server-side cookie session and return current CSRF token."""
    return AdminLoginOut(
        authenticated=True,
        csrf_token=session.csrf_token,
        idle_minutes=get_settings().session_idle_minutes,
        admin_email=get_settings().admin_email,
    )


# ------------------------------------------------------------------
# Registrations & Payment Approval
# ------------------------------------------------------------------
@router.get("/registrations")
def list_registrations(
    event_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _: AdminSession = Depends(require_admin),
) -> List[Dict[str, str]]:
    events = {e.event_id: e.name for e in sheets_service.get_events()}
    teams = {t.get("team_id", ""): t for t in sheets_service.get_all_teams()}
    members = sheets_service.get_all_members()

    query = (search or "").strip().lower()
    target_event = (event_id or "").strip()

    results: List[Dict[str, str]] = []
    for member in members:
        m_event_id = member.get("event_id", "").strip()
        if target_event and m_event_id != target_event:
            continue

        team = teams.get(member.get("team_id", "").strip(), {})
        row = {
            **member,
            "team_name": team.get("team_name", ""),
            "created_at": team.get("created_at", ""),
            "event_name": events.get(m_event_id, m_event_id),
            "payment_mode": team.get("payment_mode", "free") or "free",
            "amount": team.get("amount", "0") or "0",
            "order_id": team.get("order_id", ""),
            "payment_id": team.get("payment_id", ""),
            "utr": team.get("utr", ""),
            "payment_status": team.get("payment_status", "verified") or "verified",
            "verified_by": team.get("verified_by", ""),
            "verified_at": team.get("verified_at", ""),
            "extra_answers": team.get("extra_answers", ""),
        }

        if query:
            haystack = " ".join(
                [
                    row.get("name", ""),
                    row.get("email", ""),
                    row.get("phone", ""),
                    row.get("college", ""),
                    row.get("branch", ""),
                    row.get("team_name", ""),
                    row.get("team_id", ""),
                    row.get("member_id", ""),
                ]
            ).lower()
            if query not in haystack:
                continue

        results.append(row)

    return results


@router.post("/teams/{team_id}/payment")
async def decide_team_payment(
    team_id: str,
    payload: PaymentDecisionIn,
    background_tasks: BackgroundTasks,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    async with sheets_service.registration_lock:
        team = sheets_service.get_team_by_id(team_id)
        if team is None:
            raise HTTPException(status_code=404, detail=f"Team '{team_id}' not found.")

        new_status = "verified" if payload.decision == "approve" else "rejected"
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        updated_team = sheets_service.update_team_payment(
            team_id=team_id,
            payment_status=new_status,
            verified_by=session.actor,
            verified_at=now_iso,
        )
        event = sheets_service.get_event_by_id(team.get("event_id", ""))
        members = sheets_service.get_members_by_team_id(team_id)

    _safe_audit("payment_decision", session.actor, team.get("event_id", ""), f"{team_id} -> {new_status}")

    if new_status == "verified" and event and members:
        background_tasks.add_task(
            send_confirmation_emails_background,
            updated_team or team,
            members,
            event,
        )
        message = f"Payment approved for {team_id}. Confirmation emails queued for {len(members)} member(s)."
    else:
        message = f"Payment marked as rejected for {team_id}. No confirmation email sent."

    return {
        "team_id": team_id,
        "payment_status": new_status,
        "verified_by": session.actor,
        "verified_at": now_iso,
        "message": message,
    }


@router.patch("/members/{member_id}")
def update_member(
    member_id: str,
    payload: MemberUpdateIn,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, str]:
    if payload.attended is None and payload.position is None:
        raise HTTPException(status_code=400, detail="Provide attended or position to update.")

    updated = sheets_service.update_member_fields(
        member_id=member_id,
        attended=payload.attended,
        position=payload.position,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Member '{member_id}' not found.")
    _safe_audit(
        "member_updated",
        session.actor,
        updated.get("event_id", ""),
        f"{member_id} attended={updated.get('attended')} position={updated.get('position')}",
    )
    return updated


# ------------------------------------------------------------------
# E-Certificate Results, Ranks & Lock/Unlock (/admin/certificates)
# ------------------------------------------------------------------
@router.get("/events/{event_id}/results-overview")
def get_results_overview(
    event_id: str,
    _: AdminSession = Depends(require_admin),
) -> Dict[str, object]:
    event = _get_event_or_404(event_id)
    result = sheets_service.get_event_result(event_id)
    rank_map = _team_rank_map(result)

    teams = [
        t for t in sheets_service.get_all_teams() if t.get("event_id", "").strip() == event_id
    ]
    members = [
        m for m in sheets_service.get_all_members() if m.get("event_id", "").strip() == event_id
    ]
    members_by_team: Dict[str, List[Dict[str, str]]] = {}
    for m in members:
        members_by_team.setdefault(m.get("team_id", "").strip(), []).append(m)

    team_list = []
    for t in teams:
        tid = t.get("team_id", "").strip()
        team_list.append(
            {
                "team_id": tid,
                "team_name": t.get("team_name", ""),
                "payment_status": (t.get("payment_status", "verified") or "verified").lower(),
                "payment_mode": t.get("payment_mode", "free") or "free",
                "rank": rank_map.get(tid, ""),
                "members": members_by_team.get(tid, []),
            }
        )

    part_pending, part_skipped, sent_today, daily_remaining = _compute_certificate_recipients(
        event_id, "participation", "pending"
    )
    win_pending, win_skipped, _, _ = _compute_certificate_recipients(
        event_id, "winner", "pending"
    )
    part_failed_ids = get_failed_member_ids(event_id, "certificate_participation")
    win_failed_ids = get_failed_member_ids(event_id, "certificate_winner")

    return {
        "event": event.model_dump(),
        "result": result,
        "teams": team_list,
        "stats": {
            "participation": {
                "sent": part_skipped,
                "pending": len(part_pending),
                "failed": len(part_failed_ids),
            },
            "winner": {
                "sent": win_skipped,
                "pending": len(win_pending),
                "failed": len(win_failed_ids),
            },
            "daily_limit": get_settings().daily_email_limit,
            "sent_today": sent_today,
            "daily_remaining": daily_remaining,
        },
    }


@router.put("/events/{event_id}/results")
def save_results(
    event_id: str,
    payload: EventResultsIn,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    """Save First / Second / Third team ranks with strict uniqueness (no ties/duplicates)."""
    _get_event_or_404(event_id)
    current = sheets_service.get_event_result(event_id)
    if current.get("locked", "").strip().lower() == "yes":
        raise HTTPException(
            status_code=423,
            detail="Results are locked. Unlock with your password before making changes.",
        )

    first = payload.first_team_id.strip()
    second = payload.second_team_id.strip()
    third = payload.third_team_id.strip()

    chosen = [tid for tid in [first, second, third] if tid]
    if len(chosen) != len(set(chosen)):
        raise HTTPException(
            status_code=400,
            detail="One team cannot hold two ranks (no duplicate teams or ties allowed).",
        )

    valid_team_ids = {
        t.get("team_id", "").strip()
        for t in sheets_service.get_all_teams()
        if t.get("event_id", "").strip() == event_id
    }
    for tid in chosen:
        if tid not in valid_team_ids:
            raise HTTPException(
                status_code=400,
                detail=f"Team '{tid}' does not belong to event '{event_id}'.",
            )

    saved = sheets_service.save_event_result(
        event_id=event_id,
        first_team_id=first,
        second_team_id=second,
        third_team_id=third,
        locked="no",
    )

    # Sync Members.position cleanly so PDFs and /verify/:id match Results
    rank_map = _team_rank_map(saved)
    for m in sheets_service.get_all_members():
        if m.get("event_id", "").strip() != event_id:
            continue
        new_pos = rank_map.get(m.get("team_id", "").strip(), "")
        if m.get("position", "").strip() != new_pos:
            sheets_service.update_member_fields(m["member_id"], position=new_pos)

    _safe_audit(
        "results_saved",
        session.actor,
        event_id,
        f"1st={first or '-'} 2nd={second or '-'} 3rd={third or '-'}",
    )
    return {"status": "saved", "result": saved}


@router.post("/events/{event_id}/results/lock")
def lock_results(
    event_id: str,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    _get_event_or_404(event_id)
    current = sheets_service.get_event_result(event_id)
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    saved = sheets_service.save_event_result(
        event_id=event_id,
        first_team_id=current.get("first_team_id", ""),
        second_team_id=current.get("second_team_id", ""),
        third_team_id=current.get("third_team_id", ""),
        locked="yes",
        locked_at=now_iso,
        locked_by=session.actor,
    )
    _safe_audit("results_locked", session.actor, event_id, "Results locked")
    return {"status": "locked", "result": saved}


@router.post("/events/{event_id}/results/unlock")
def unlock_results(
    event_id: str,
    payload: UnlockResultsIn,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    """Unlocking results requires re-entering the admin password and is audit-logged."""
    _get_event_or_404(event_id)
    try:
        ok = verify_admin_password(payload.password)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not ok:
        _safe_audit("unlock_denied", session.actor, event_id, "Wrong password on unlock")
        raise HTTPException(status_code=401, detail="Invalid admin password.")

    current = sheets_service.get_event_result(event_id)
    saved = sheets_service.save_event_result(
        event_id=event_id,
        first_team_id=current.get("first_team_id", ""),
        second_team_id=current.get("second_team_id", ""),
        third_team_id=current.get("third_team_id", ""),
        locked="no",
        locked_at="",
        locked_by="",
    )
    _safe_audit("results_unlocked", session.actor, event_id, "Unlocked after password re-verification")
    return {"status": "unlocked", "result": saved}


# ------------------------------------------------------------------
# Certificate PDF Preview / Download / Team Print
# ------------------------------------------------------------------
@router.get("/certificates/pdf/member/{member_id}")
@router.get("/preview/certificate/{member_id}")
def get_member_certificate_pdf(
    member_id: str,
    download: int = Query(default=0),
    _: AdminSession = Depends(require_admin),
) -> RawResponse:
    member = next(
        (m for m in sheets_service.get_all_members() if m.get("member_id", "").strip() == member_id.strip()),
        None,
    )
    if member is None:
        raise HTTPException(status_code=404, detail=f"Member '{member_id}' not found.")

    event = _get_event_or_404(member.get("event_id", ""))
    team = sheets_service.get_team_by_id(member.get("team_id", "")) or {}
    rank_map = _team_rank_map(sheets_service.get_event_result(event.event_id))
    rank = rank_map.get(member.get("team_id", "").strip(), member.get("position", "").strip())

    entry = _build_certificate_pdf_entry(
        member, event, team_name=team.get("team_name", ""), rank=rank, ensure_id=True
    )
    pdf_bytes = generate_certificate_pdf(**entry)
    filename = build_certificate_filename(entry["participant_name"], event.name, is_winner=bool(rank))
    disp = "attachment" if download else "inline"
    return RawResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disp}; filename="{filename}"'},
    )


@router.get("/certificates/pdf/team/{team_id}")
def get_team_winner_certificates_pdf(
    team_id: str,
    download: int = Query(default=0),
    _: AdminSession = Depends(require_admin),
) -> RawResponse:
    """Return a single multi-page A4 landscape PDF for all members of a winning team."""
    team = sheets_service.get_team_by_id(team_id)
    if team is None:
        raise HTTPException(status_code=404, detail=f"Team '{team_id}' not found.")
    event = _get_event_or_404(team.get("event_id", ""))
    rank_map = _team_rank_map(sheets_service.get_event_result(event.event_id))
    rank = rank_map.get(team_id.strip(), "")
    if not rank:
        raise HTTPException(status_code=400, detail="Team is not assigned a winning rank (First/Second/Third).")

    members = sheets_service.get_members_by_team_id(team_id)
    if not members:
        raise HTTPException(status_code=404, detail="No members found in this team.")

    entries = [
        _build_certificate_pdf_entry(m, event, team_name=team.get("team_name", ""), rank=rank, ensure_id=True)
        for m in members
    ]
    pdf_bytes = generate_team_certificates_pdf(
        entries, title=f"Techkruti {rank} Place - {team.get('team_name', team_id)}"
    )
    filename = build_certificate_filename(team.get("team_name", team_id), event.name, is_winner=True)
    disp = "attachment" if download else "inline"
    return RawResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disp}; filename="{filename}"'},
    )


# ------------------------------------------------------------------
# Permission-Gated Certificate Sending (Single-Use 5-Min Token)
# ------------------------------------------------------------------
@router.post("/certificates/prepare-send")
def prepare_certificate_send(
    payload: PrepareSendIn,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    """Build exact recipient preview + 5-min single-use confirmation token."""
    event = _get_event_or_404(payload.event_id)
    cfg = get_settings()

    recipients, skipped_sent, sent_today, daily_remaining = _compute_certificate_recipients(
        event.event_id, payload.cert_type, payload.mode
    )
    if not recipients:
        msg = (
            "Daily email limit reached for today. Resume tomorrow."
            if daily_remaining == 0
            else f"No pending {payload.cert_type} certificates to send for {event.name}."
        )
        return {
            "can_send": False,
            "message": msg,
            "count": 0,
            "recipients": [],
            "skipped_already_sent": skipped_sent,
            "daily_limit": cfg.daily_email_limit,
            "sent_today": sent_today,
            "daily_remaining": daily_remaining,
        }

    token_rec = create_confirmation_token(
        event_id=event.event_id,
        cert_type=payload.cert_type,
        mode=payload.mode,
        recipients=recipients,
        ttl_seconds=cfg.confirm_token_ttl_seconds,
    )
    expires_at = (
        datetime.now(timezone.utc) + timedelta(seconds=cfg.confirm_token_ttl_seconds)
    ).isoformat(timespec="seconds")

    _safe_audit(
        "send_prepared",
        session.actor,
        event.event_id,
        f"type={payload.cert_type} mode={payload.mode} count={len(recipients)}",
    )
    return {
        "can_send": True,
        "confirmation_token": token_rec.token,
        "expires_at": expires_at,
        "expires_in_seconds": cfg.confirm_token_ttl_seconds,
        "event_id": event.event_id,
        "event_name": event.name,
        "cert_type": payload.cert_type,
        "mode": payload.mode,
        "count": len(recipients),
        "recipients": [
            {
                "member_id": r["member_id"],
                "name": r.get("name", ""),
                "email": r.get("email", ""),
                "team_name": r.get("team_name", ""),
                "rank": r.get("rank", ""),
            }
            for r in recipients
        ],
        "sample_member_id": recipients[0]["member_id"],
        "skipped_already_sent": skipped_sent,
        "daily_limit": cfg.daily_email_limit,
        "sent_today": sent_today,
        "daily_remaining": daily_remaining,
    }


@router.post("/certificates/confirm-send")
def confirm_certificate_send(
    payload: ConfirmSendIn,
    background_tasks: BackgroundTasks,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    """
    Execute a prepared certificate send ONLY after:
    1) Valid admin password re-entered (bcrypt verified)
    2) Single-use confirmation token exists, is unused, and < 5 minutes old
    3) Recipient list hash matches EXACTLY what was previewed
    """
    import time

    try:
        pw_ok = verify_admin_password(payload.password)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if not pw_ok:
        _safe_audit("send_denied_bad_password", session.actor, details="Wrong password on confirm-send")
        raise HTTPException(status_code=401, detail="Invalid admin password.")

    token_rec = get_token(payload.confirmation_token)
    if token_rec is None:
        raise HTTPException(status_code=400, detail="Invalid confirmation token.")
    if token_rec.used or is_jti_used_in_audit(token_rec.jti, sheets_service.get_audit_logs(limit=200)):
        raise HTTPException(status_code=400, detail="Confirmation token has already been used.")
    if time.time() > token_rec.expires_at:
        raise HTTPException(status_code=400, detail="Confirmation token has expired (5 min limit). Please prepare again.")

    # Recompute exact recipient list right now and reject if anything changed!
    current_recipients, _, _, _ = _compute_certificate_recipients(
        token_rec.event_id, token_rec.cert_type, token_rec.mode
    )
    current_hash = compute_recipient_list_hash(current_recipients, token_rec.cert_type)
    if current_hash != token_rec.recipient_hash:
        _safe_audit(
            "send_blocked_changed_list",
            session.actor,
            token_rec.event_id,
            f"type={token_rec.cert_type} list changed before confirm",
        )
        raise HTTPException(
            status_code=409,
            detail="The recipient list changed after preview. Please review and confirm again.",
        )

    # Atomically mark token as USED (single-use guarantee)
    consume_token(token_rec)

    event = _get_event_or_404(token_rec.event_id)
    mail_type = (
        "certificate_winner"
        if token_rec.cert_type == "winner"
        else "certificate_participation"
    )
    _safe_audit(
        "send_confirmed",
        session.actor,
        event.event_id,
        f"type={token_rec.cert_type} mode={token_rec.mode} count={len(current_recipients)} jti={token_rec.jti}",
    )

    background_tasks.add_task(
        send_bulk_emails_background,
        event.event_id,
        mail_type,
        current_recipients,
        lambda member: _build_certificate_message(
            member,
            event,
            team_name=member.get("team_name", ""),
            rank=member.get("rank", ""),
        ),
        1.0,
        get_settings().daily_email_limit,
    )

    return {
        "status": "queued",
        "event_id": event.event_id,
        "cert_type": token_rec.cert_type,
        "queued": len(current_recipients),
        "message": f"Confirmed! Queued {len(current_recipients)} {token_rec.cert_type} certificate(s) to send individually (no CC/BCC).",
    }


@router.post("/send/certificates/{event_id}")
def blocked_direct_certificate_send(
    event_id: str,
    _: AdminSession = Depends(require_admin_csrf),
):
    """Disabled direct endpoint: sending ALWAYS requires prepare-send + password confirm-send."""
    raise HTTPException(
        status_code=403,
        detail="Sending without explicit confirmation token and password is disabled.",
    )


# ------------------------------------------------------------------
# Existing Email Stats, Guidelines, Test Mail, Retry & Audit Log
# ------------------------------------------------------------------
@router.get("/email-stats")
def email_stats(
    event_id: str = Query(..., min_length=1),
    _: AdminSession = Depends(require_admin),
) -> Dict[str, Dict[str, int]]:
    _get_event_or_404(event_id)
    teams = {t.get("team_id", "").strip(): t for t in sheets_service.get_all_teams()}
    members = [
        m for m in sheets_service.get_all_members() if m.get("event_id", "").strip() == event_id.strip()
    ]
    all_ids = [m.get("member_id", "") for m in members]
    verified_member_ids = [
        m.get("member_id", "")
        for m in members
        if (teams.get(m.get("team_id", "").strip(), {}).get("payment_status", "verified") or "verified").lower()
        == "verified"
    ]
    leader_ids = [
        m.get("member_id", "")
        for m in members
        if m.get("is_leader", "").strip().lower() == "yes"
        and (teams.get(m.get("team_id", "").strip(), {}).get("payment_status", "verified") or "verified").lower()
        == "verified"
    ]
    confirmation_targets = (
        leader_ids if get_settings().confirmation_leader_only else verified_member_ids
    )
    attended_ids = [
        m.get("member_id", "")
        for m in members
        if m.get("attended", "").strip().lower() == "yes"
    ]

    return {
        "confirmation": compute_email_stats(event_id, "confirmation", confirmation_targets),
        "guidelines": compute_email_stats(event_id, "guidelines", all_ids),
        "certificate": compute_email_stats(event_id, "certificate_participation", attended_ids),
    }


@router.get("/preview/guidelines/{event_id}")
def preview_guidelines(
    event_id: str,
    _: AdminSession = Depends(require_admin),
) -> Dict[str, str]:
    event = _get_event_or_404(event_id)
    subject, html_body = render_guidelines_email("Participant Name", event)
    return {"subject": subject, "html": html_body, "event_name": event.name}


@router.post("/send/test")
def send_test_mail(
    payload: TestEmailIn,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, str]:
    event = _get_event_or_404(payload.event_id)
    admin_email = get_settings().admin_email
    if not admin_email:
        raise HTTPException(status_code=400, detail="ADMIN_EMAIL is not configured in .env.")

    if payload.mail_type == "guidelines":
        subject, html_body = render_guidelines_email("Admin Preview", event)
        attachment = None
    elif payload.mail_type == "confirmation":
        sample_team = {
            "team_id": "TEAM-TEST01",
            "event_id": event.event_id,
            "team_name": "Sample Team",
            "leader_email": admin_email,
        }
        sample_members = [
            {"name": "Admin Preview", "email": admin_email, "is_leader": "yes"},
            {"name": "Teammate Demo", "email": "teammate@example.com", "is_leader": "no"},
        ]
        subject, html_body = render_confirmation_email(
            sample_members[0], sample_team, sample_members, event
        )
        attachment = None
    else:
        sample_member = {
            "member_id": "MEM-TEST01",
            "name": "Admin Preview Participant",
            "college": get_settings().college_name,
            "position": "",
            "certificate_id": "CERT-PREVIEW00000001",
        }
        subject, html_body, attachment = _build_certificate_message(
            sample_member, event, team_name="Sample Team", ensure_id=False
        )

    send_email(admin_email, f"[TEST] {subject}", html_body, attachment=attachment)
    _safe_audit("test_email_sent", session.actor, event.event_id, f"type={payload.mail_type}")
    return {"status": "sent", "to": admin_email, "mail_type": payload.mail_type}


@router.post("/send/guidelines/{event_id}")
def send_guidelines_bulk(
    event_id: str,
    background_tasks: BackgroundTasks,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    event = _get_event_or_404(event_id)
    members = [
        m for m in sheets_service.get_all_members() if m.get("event_id", "").strip() == event.event_id
    ]
    already_sent = get_sent_member_ids(event.event_id, "guidelines")
    pending = [m for m in members if m.get("member_id", "").strip() not in already_sent]
    if not pending:
        return {
            "status": "nothing_to_send",
            "queued": 0,
            "skipped_already_sent": len(members),
            "message": "All registered members have already received guidelines.",
        }

    _safe_audit("guidelines_send_started", session.actor, event.event_id, f"count={len(pending)}")
    background_tasks.add_task(
        send_bulk_emails_background,
        event.event_id,
        "guidelines",
        pending,
        lambda member: (
            *render_guidelines_email(member.get("name", "Participant"), event),
            None,
        ),
        1.0,
        get_settings().daily_email_limit,
    )
    return {
        "status": "queued",
        "queued": len(pending),
        "skipped_already_sent": len(members) - len(pending),
        "message": f"Queued {len(pending)} guidelines email(s) to send in the background.",
    }


@router.post("/send/retry-failed")
def retry_failed(
    payload: RetryFailedIn,
    background_tasks: BackgroundTasks,
    session: AdminSession = Depends(require_admin_csrf),
) -> Dict[str, object]:
    if payload.mail_type == "certificate":
        raise HTTPException(
            status_code=403,
            detail="Retry failed certificates via /api/admin/certificates/prepare-send with mode='retry_failed'.",
        )

    event = _get_event_or_404(payload.event_id)
    failed_ids = get_failed_member_ids(event.event_id, payload.mail_type)
    if not failed_ids:
        return {
            "status": "nothing_to_retry",
            "queued": 0,
            "message": f"No failed {payload.mail_type} emails found for {event.name}.",
        }

    all_members = sheets_service.get_all_members()
    teams_by_id = {t.get("team_id", "").strip(): t for t in sheets_service.get_all_teams()}
    targets = [
        m
        for m in all_members
        if m.get("event_id", "").strip() == event.event_id
        and m.get("member_id", "").strip() in failed_ids
    ]

    if payload.mail_type == "guidelines":
        builder = lambda member: (
            *render_guidelines_email(member.get("name", "Participant"), event),
            None,
        )
    else:
        members_by_team: Dict[str, List[Dict[str, str]]] = {}
        for m in all_members:
            members_by_team.setdefault(m.get("team_id", "").strip(), []).append(m)

        def builder(member: Dict[str, str]):
            tid = member.get("team_id", "").strip()
            team = teams_by_id.get(tid, {"team_id": tid, "team_name": ""})
            return (
                *render_confirmation_email(member, team, members_by_team.get(tid, [member]), event),
                None,
            )

    _safe_audit("retry_failed_started", session.actor, event.event_id, f"type={payload.mail_type} count={len(targets)}")
    background_tasks.add_task(
        send_bulk_emails_background,
        event.event_id,
        payload.mail_type,
        targets,
        builder,
        1.0,
        get_settings().daily_email_limit,
    )
    return {
        "status": "queued",
        "queued": len(targets),
        "message": f"Queued retry for {len(targets)} failed {payload.mail_type} email(s).",
    }


@router.get("/audit-logs")
def read_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _: AdminSession = Depends(require_admin),
) -> List[Dict[str, str]]:
    return sheets_service.get_audit_logs(limit=limit)
