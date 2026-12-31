"""
Public API endpoints (no login required).

- GET  /api/health                  -> server & Google Sheets status
- GET  /api/events                  -> cached list of events (60s TTL) with fee & extra questions
- POST /api/register                -> free events (auto-verified) & upi_manual (pending)
- GET  /api/verify/{certificate_id} -> public certificate check (ONLY name, event, position)
"""

import logging
from typing import List

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.config import get_settings
from app.email_service import send_confirmation_emails_background
from app.events_form_config import validate_extra_answers
from app.limiter import limiter
from app.payment_service import validate_utr_format
from app.schemas import (
    CertificateVerifyOut,
    EventOut,
    HealthOut,
    RegistrationIn,
    RegistrationOut,
)
from app.sheets_service import sheets_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["public"])
settings = get_settings()


@router.get("/health", response_model=HealthOut)
def health_check() -> HealthOut:
    current_settings = get_settings()
    detail = None
    if not sheets_service.is_connected:
        detail = (
            "Google Sheets not connected yet. Set GOOGLE_SHEET_ID and "
            "service account credentials in backend/.env."
        )
    return HealthOut(
        status="ok",
        sheets_connected=sheets_service.is_connected,
        email_mode=current_settings.email_mode,
        events_cached=sheets_service.has_valid_events_cache,
        detail=detail,
    )


@router.get("/events", response_model=List[EventOut])
def list_events() -> List[EventOut]:
    try:
        return sheets_service.get_events()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Failed to read events from Google Sheets.")
        raise HTTPException(
            status_code=502,
            detail="Could not load events from Google Sheets right now.",
        ) from exc


@router.post("/register", response_model=RegistrationOut, status_code=201)
@limiter.limit(settings.register_rate_limit)
async def register_team(
    request: Request,
    payload: RegistrationIn,
    background_tasks: BackgroundTasks,
) -> RegistrationOut:
    """
    Register a team of 1-4 members for a free event or a manual UPI paid event.

    - Free event (fee_inr == 0): payment_status='verified' -> emails every member immediately.
    - upi_manual (fee_inr > 0): requires unique 12-digit UTR -> payment_status='pending',
      NO email sent until Admin clicks Approve.
    - razorpay (fee_inr > 0): must go through POST /api/payments/razorpay/order & /verify.
    """
    cfg = get_settings()
    async with sheets_service.registration_lock:
        try:
            event = sheets_service.get_event_by_id(payload.event_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Failed to load event during registration.")
            raise HTTPException(
                status_code=502,
                detail="Could not verify event details right now. Please try again.",
            ) from exc

        if event is None:
            raise HTTPException(status_code=404, detail="Selected event was not found.")
        if not event.registration_open:
            raise HTTPException(
                status_code=400,
                detail=f"Registration is currently closed for {event.name}.",
            )

        member_count = len(payload.members)
        if member_count < event.min_size or member_count > event.max_size:
            size_msg = (
                f"exactly {event.min_size} member(s)"
                if event.min_size == event.max_size
                else f"{event.min_size} to {event.max_size} members"
            )
            raise HTTPException(
                status_code=400,
                detail=f"{event.name} requires {size_msg}. You submitted {member_count}.",
            )

        try:
            cleaned_extra = validate_extra_answers(event.event_id, payload.extra_answers)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        try:
            existing_emails = sheets_service.find_registered_emails_for_event(event.event_id)
        except Exception as exc:
            logger.exception("Failed to read Members tab for duplicate check.")
            raise HTTPException(
                status_code=502,
                detail="Could not verify existing registrations. Please try again.",
            ) from exc

        conflicts = [m.email for m in payload.members if m.email in existing_emails]
        if conflicts:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Already registered for {event.name}: {', '.join(conflicts)}. "
                    "Each email can register only once per event."
                ),
            )

        # Determine payment mode & initial status using server-side fee_inr
        if event.fee_inr == 0:
            payment_mode = "free"
            amount = 0
            utr = ""
            payment_status = "verified"
        elif cfg.payment_mode.strip().lower() == "upi_manual":
            try:
                utr = validate_utr_format(payload.utr or "")
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            if utr in sheets_service.find_used_utrs():
                raise HTTPException(
                    status_code=409,
                    detail="This UTR number has already been submitted. Please check your receipt.",
                )
            payment_mode = "upi_manual"
            amount = event.fee_inr
            payment_status = "pending"
        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{event.name} requires payment of INR {event.fee_inr} via Razorpay. "
                    "Please complete payment through the checkout step."
                ),
            )

        members_data = [m.model_dump() for m in payload.members]
        try:
            team_record, member_records = sheets_service.create_team_with_members(
                event_id=event.event_id,
                team_name=payload.team_name,
                members_data=members_data,
                extra_answers=cleaned_extra,
                payment_mode=payment_mode,
                amount=amount,
                utr=utr,
                payment_status=payment_status,
            )
        except Exception as exc:
            logger.exception("Failed to write registration to Google Sheets.")
            raise HTTPException(
                status_code=502,
                detail="Could not save your registration right now. Please try again.",
            ) from exc

    # ONLY send confirmation emails when payment_status is verified (free events here).
    if payment_status == "verified":
        background_tasks.add_task(
            send_confirmation_emails_background,
            team_record,
            member_records,
            event,
        )
        msg = (
            "Registration confirmed! Confirmation emails are being sent individually "
            "to every team member."
        )
    else:
        msg = (
            "Registration received! Your payment is marked as PENDING until our admin "
            "verifies your UTR with the bank statement. Confirmation emails will be sent "
            "after approval."
        )

    return RegistrationOut(
        team_id=team_record["team_id"],
        event_id=event.event_id,
        event_name=event.name,
        team_name=payload.team_name,
        member_count=member_count,
        leader_email=team_record["leader_email"],
        payment_mode=payment_mode,
        amount=amount,
        payment_status=payment_status,
        message=msg,
    )


@router.get("/verify/{certificate_id}", response_model=CertificateVerifyOut)
@limiter.limit("30/minute")
def verify_certificate(request: Request, certificate_id: str) -> CertificateVerifyOut:
    """
    Public certificate verification endpoint.
    Privacy rule: returns ONLY name, event, and position (no email/phone/college).
    """
    member = sheets_service.get_member_by_certificate_id(certificate_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Certificate ID not found.")

    event = sheets_service.get_event_by_id(member.get("event_id", ""))
    event_name = event.name if event else member.get("event_id", "")
    position = member.get("position", "").strip() or "Participant"

    return CertificateVerifyOut(
        certificate_id=member.get("certificate_id", "").strip(),
        name=member.get("name", "").strip(),
        event=event_name,
        position=position,
    )
