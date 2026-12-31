"""
Payment endpoints supporting PAYMENT_MODE = razorpay | upi_manual.

- GET  /api/payments/config         -> safe public payment settings (no secrets!)
- POST /api/payments/razorpay/order -> validate team, create backend order, save pending
- POST /api/payments/razorpay/verify-> verify HMAC + amount + currency + order_id, email team
- POST /api/webhooks/razorpay       -> verify webhook HMAC, handle duplicates idempotently
"""

import json
import logging
from datetime import datetime, timezone
from typing import Dict

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from app.config import get_settings
from app.email_service import send_confirmation_emails_background
from app.events_form_config import validate_extra_answers
from app.limiter import limiter
from app.payment_service import (
    create_razorpay_order,
    fetch_razorpay_payment,
    validate_payment_matches_order,
    verify_razorpay_checkout_signature,
    verify_razorpay_webhook_signature,
)
from app.schemas import RazorpayOrderOut, RazorpayVerifyIn, RegistrationIn
from app.sheets_service import sheets_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["payments"])
settings = get_settings()


def _validate_team_and_duplicates(payload: RegistrationIn):
    """Shared validation for both Razorpay orders and direct registration."""
    event = sheets_service.get_event_by_id(payload.event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Selected event was not found.")
    if not event.registration_open:
        raise HTTPException(
            status_code=400, detail=f"Registration is currently closed for {event.name}."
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

    existing_emails = sheets_service.find_registered_emails_for_event(event.event_id)
    conflicts = [m.email for m in payload.members if m.email in existing_emails]
    if conflicts:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Already registered for {event.name}: {', '.join(conflicts)}. "
                "Each email can register only once per event."
            ),
        )

    return event, cleaned_extra


@router.get("/payments/config")
def get_public_payment_config() -> Dict[str, object]:
    """Return non-secret payment config so the frontend knows which UI step to show."""
    cfg = get_settings()
    return {
        "payment_mode": cfg.payment_mode.strip().lower(),
        "razorpay_key_id": cfg.razorpay_key_id if cfg.payment_mode.lower() == "razorpay" else "",
        "upi_id": cfg.upi_id if cfg.payment_mode.lower() == "upi_manual" else "",
        "upi_name": cfg.upi_name,
    }


@router.post("/payments/razorpay/order", response_model=RazorpayOrderOut, status_code=201)
@limiter.limit(settings.register_rate_limit)
async def create_order_for_registration(
    request: Request,
    payload: RegistrationIn,
) -> RazorpayOrderOut:
    """
    Create a Razorpay order using the backend's authoritative fee_inr.
    Saves the team & members with payment_status='pending' and NO email sent yet.
    """
    cfg = get_settings()
    if cfg.payment_mode.strip().lower() != "razorpay":
        raise HTTPException(
            status_code=400,
            detail=f"Razorpay mode is not active (current PAYMENT_MODE={cfg.payment_mode}).",
        )

    async with sheets_service.registration_lock:
        event, cleaned_extra = _validate_team_and_duplicates(payload)
        if event.fee_inr <= 0:
            raise HTTPException(
                status_code=400,
                detail=f"{event.name} is free — use POST /api/register directly.",
            )

        receipt = f"TK-{event.event_id[:12]}-{payload.team_name[:8]}".replace(" ", "")
        try:
            order = create_razorpay_order(
                amount_inr=event.fee_inr,
                receipt=receipt,
                notes={"event_id": event.event_id, "team_name": payload.team_name},
                settings=cfg,
            )
        except Exception as exc:
            logger.exception("Failed to create Razorpay order.")
            raise HTTPException(
                status_code=502, detail=f"Could not create payment order: {exc}"
            ) from exc

        order_id = str(order.get("id", "")).strip()
        if not order_id:
            raise HTTPException(status_code=502, detail="Razorpay returned no order ID.")

        members_data = [m.model_dump() for m in payload.members]
        team_record, _ = sheets_service.create_team_with_members(
            event_id=event.event_id,
            team_name=payload.team_name,
            members_data=members_data,
            extra_answers=cleaned_extra,
            payment_mode="razorpay",
            amount=event.fee_inr,
            order_id=order_id,
            payment_status="pending",
        )

    return RazorpayOrderOut(
        team_id=team_record["team_id"],
        event_id=event.event_id,
        event_name=event.name,
        team_name=payload.team_name,
        order_id=order_id,
        amount_paise=event.fee_inr * 100,
        amount_inr=event.fee_inr,
        currency="INR",
        key_id=cfg.razorpay_key_id,
    )


@router.post("/payments/razorpay/verify")
@limiter.limit(settings.register_rate_limit)
async def verify_razorpay_payment(
    request: Request,
    payload: RazorpayVerifyIn,
    background_tasks: BackgroundTasks,
) -> Dict[str, object]:
    """
    Verify Razorpay checkout signature + fetch payment from Razorpay API
    to confirm amount, currency (INR), and order_id before marking verified.
    """
    cfg = get_settings()
    async with sheets_service.registration_lock:
        team = sheets_service.get_team_by_id(payload.team_id)
        if team is None:
            raise HTTPException(status_code=404, detail="Team not found.")

        expected_order_id = team.get("order_id", "").strip()
        if not expected_order_id or expected_order_id != payload.razorpay_order_id.strip():
            raise HTTPException(status_code=400, detail="Order ID does not match this team.")

        # Idempotent: already verified -> return OK without re-sending emails
        if team.get("payment_status", "").strip().lower() == "verified":
            return {
                "status": "already_verified",
                "team_id": team["team_id"],
                "payment_status": "verified",
            }

        # 1. Verify HMAC-SHA256 signature
        try:
            sig_ok = verify_razorpay_checkout_signature(
                payload.razorpay_order_id,
                payload.razorpay_payment_id,
                payload.razorpay_signature,
                settings=cfg,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        if not sig_ok:
            raise HTTPException(status_code=400, detail="Invalid Razorpay payment signature.")

        # 2. Fetch payment directly from Razorpay & verify amount, currency, order_id
        try:
            payment_entity = fetch_razorpay_payment(payload.razorpay_payment_id, settings=cfg)
        except Exception as exc:
            logger.exception("Failed to fetch Razorpay payment %s", payload.razorpay_payment_id)
            raise HTTPException(
                status_code=502, detail="Could not verify payment with Razorpay."
            ) from exc

        expected_amount_inr = int(float(team.get("amount", "0") or 0))
        try:
            validate_payment_matches_order(expected_order_id, expected_amount_inr, payment_entity)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        verified_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        updated_team = sheets_service.update_team_payment(
            team_id=team["team_id"],
            payment_status="verified",
            payment_id=payload.razorpay_payment_id,
            verified_by="razorpay_checkout",
            verified_at=verified_at,
        )
        event = sheets_service.get_event_by_id(team.get("event_id", ""))
        members = sheets_service.get_members_by_team_id(team["team_id"])

    if event and members:
        background_tasks.add_task(
            send_confirmation_emails_background,
            updated_team or team,
            members,
            event,
        )

    return {
        "status": "verified",
        "team_id": team["team_id"],
        "event_id": team.get("event_id", ""),
        "event_name": event.name if event else "",
        "team_name": team.get("team_name", ""),
        "member_count": len(members),
        "leader_email": team.get("leader_email", ""),
        "payment_status": "verified",
    }


@router.post("/webhooks/razorpay")
async def razorpay_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> Dict[str, str]:
    """
    Razorpay webhook endpoint with signature verification & duplicate handling.
    Safe to receive the same webhook event multiple times.
    """
    cfg = get_settings()
    raw_body = await request.body()
    signature_header = request.headers.get("X-Razorpay-Signature", "")

    try:
        sig_ok = verify_razorpay_webhook_signature(raw_body, signature_header, settings=cfg)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if not sig_ok:
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")

    try:
        event_payload = json.loads(raw_body.decode("utf-8"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON webhook payload.") from exc

    webhook_event = str(event_payload.get("event", "")).strip()
    if webhook_event not in {"payment.captured", "order.paid"}:
        return {"status": "ignored", "event": webhook_event}

    payment_entity = (
        event_payload.get("payload", {}).get("payment", {}).get("entity", {})
    )
    order_id = str(payment_entity.get("order_id", "")).strip()
    payment_id = str(payment_entity.get("id", "")).strip()
    if not order_id:
        return {"status": "ignored", "reason": "missing_order_id"}

    async with sheets_service.registration_lock:
        team = sheets_service.get_team_by_order_id(order_id)
        if team is None:
            return {"status": "ignored", "reason": "unknown_order"}

        # Duplicate webhook protection: if already verified, return 200 OK without re-sending!
        if team.get("payment_status", "").strip().lower() == "verified":
            return {"status": "duplicate_ignored", "team_id": team["team_id"]}

        expected_amount_inr = int(float(team.get("amount", "0") or 0))
        try:
            validate_payment_matches_order(order_id, expected_amount_inr, payment_entity)
        except ValueError as exc:
            logger.warning("Webhook payment mismatch for team %s: %s", team["team_id"], exc)
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        verified_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        updated_team = sheets_service.update_team_payment(
            team_id=team["team_id"],
            payment_status="verified",
            payment_id=payment_id,
            verified_by="razorpay_webhook",
            verified_at=verified_at,
        )
        event = sheets_service.get_event_by_id(team.get("event_id", ""))
        members = sheets_service.get_members_by_team_id(team["team_id"])

    if event and members:
        background_tasks.add_task(
            send_confirmation_emails_background,
            updated_team or team,
            members,
            event,
        )

    return {"status": "verified", "team_id": team["team_id"]}
