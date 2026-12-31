"""
Payment verification helpers for Razorpay and manual UPI modes.

Security rules:
- Backend ALWAYS computes the payable amount (never trust browser amount).
- Razorpay signatures (checkout & webhook) are verified with constant-time HMAC-SHA256.
- Payment amount (in paise), currency (INR), and order_id must match exactly.
- Manual UPI UTR must be exactly 12 digits and never auto-approves.
"""

import hashlib
import hmac
import re
from typing import Any, Dict

import httpx

from app.config import Settings, get_settings

UTR_PATTERN = re.compile(r"^\d{12}$")


def validate_utr_format(utr: str) -> str:
    """Validate and return a clean 12-digit numeric UTR string."""
    cleaned = str(utr or "").strip()
    if not UTR_PATTERN.match(cleaned):
        raise ValueError("UTR must be exactly 12 numeric digits (from your UPI app receipt).")
    return cleaned


def compute_razorpay_checkout_signature(
    order_id: str, payment_id: str, key_secret: str
) -> str:
    payload = f"{order_id}|{payment_id}".encode("utf-8")
    return hmac.new(key_secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_razorpay_checkout_signature(
    order_id: str,
    payment_id: str,
    signature: str,
    settings: Settings | None = None,
) -> bool:
    """Constant-time HMAC-SHA256 verification for Razorpay Checkout callback."""
    cfg = settings or get_settings()
    if not cfg.razorpay_key_secret:
        raise RuntimeError("RAZORPAY_KEY_SECRET is not configured in .env.")
    expected = compute_razorpay_checkout_signature(
        order_id, payment_id, cfg.razorpay_key_secret
    )
    return hmac.compare_digest(expected, str(signature or "").strip())


def compute_razorpay_webhook_signature(raw_body: bytes, webhook_secret: str) -> str:
    return hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_razorpay_webhook_signature(
    raw_body: bytes,
    signature_header: str,
    settings: Settings | None = None,
) -> bool:
    """Constant-time HMAC-SHA256 verification for Razorpay webhooks."""
    cfg = settings or get_settings()
    if not cfg.razorpay_webhook_secret:
        raise RuntimeError("RAZORPAY_WEBHOOK_SECRET is not configured in .env.")
    expected = compute_razorpay_webhook_signature(raw_body, cfg.razorpay_webhook_secret)
    return hmac.compare_digest(expected, str(signature_header or "").strip())


def validate_payment_matches_order(
    expected_order_id: str,
    expected_amount_inr: int,
    payment_entity: Dict[str, Any],
) -> None:
    """
    Strictly verify Razorpay payment entity against the server's saved order.
    Raises ValueError on any mismatch in order_id, currency, or amount.
    """
    expected_paise = int(expected_amount_inr) * 100
    actual_order_id = str(payment_entity.get("order_id", "")).strip()
    actual_currency = str(payment_entity.get("currency", "")).strip().upper()
    actual_amount = int(payment_entity.get("amount", -1))

    if actual_order_id != expected_order_id.strip():
        raise ValueError(
            f"Order ID mismatch (expected {expected_order_id}, got {actual_order_id})."
        )
    if actual_currency != "INR":
        raise ValueError(f"Currency mismatch (expected INR, got {actual_currency}).")
    if actual_amount != expected_paise:
        raise ValueError(
            f"Amount mismatch (expected {expected_paise} paise, got {actual_amount} paise)."
        )


def create_razorpay_order(
    amount_inr: int,
    receipt: str,
    notes: Dict[str, str] | None = None,
    settings: Settings | None = None,
) -> Dict[str, Any]:
    """Create a Razorpay order via REST API using server-computed amount in paise."""
    cfg = settings or get_settings()
    if not cfg.razorpay_key_id or not cfg.razorpay_key_secret:
        raise RuntimeError(
            "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be set in backend/.env "
            "when PAYMENT_MODE=razorpay."
        )

    payload = {
        "amount": int(amount_inr) * 100,
        "currency": "INR",
        "receipt": receipt[:40],
        "notes": notes or {},
    }
    response = httpx.post(
        "https://api.razorpay.com/v1/orders",
        json=payload,
        auth=(cfg.razorpay_key_id, cfg.razorpay_key_secret),
        timeout=20.0,
    )
    response.raise_for_status()
    return response.json()


def fetch_razorpay_payment(
    payment_id: str, settings: Settings | None = None
) -> Dict[str, Any]:
    """Fetch payment details directly from Razorpay to confirm amount, currency, and order."""
    cfg = settings or get_settings()
    if not cfg.razorpay_key_id or not cfg.razorpay_key_secret:
        raise RuntimeError(
            "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET must be set in backend/.env."
        )

    response = httpx.get(
        f"https://api.razorpay.com/v1/payments/{payment_id}",
        auth=(cfg.razorpay_key_id, cfg.razorpay_key_secret),
        timeout=20.0,
    )
    response.raise_for_status()
    return response.json()
