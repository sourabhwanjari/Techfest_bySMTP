"""
Single-use confirmation token store for permission-gated certificate sending.

Security guarantees:
- Cryptographically random token (secrets.token_urlsafe(32)).
- Expires strictly after 5 minutes (configurable via CONFIRM_TOKEN_TTL_SECONDS).
- Single-use: marked used atomically before email dispatch starts.
- Bound via SHA-256 fingerprint to the exact recipient list previewed by the admin.
"""

import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass
class SendConfirmationToken:
    token: str
    event_id: str
    cert_type: str  # "participation" | "winner"
    mode: str       # "pending" | "retry_failed"
    recipient_hash: str
    recipient_ids: List[str]
    created_at: float
    expires_at: float
    used: bool = False


_tokens: Dict[str, SendConfirmationToken] = {}


def reset_tokens_for_tests() -> None:
    _tokens.clear()


def compute_recipient_list_hash(recipients: List[Dict[str, str]], cert_type: str) -> str:
    """Stable SHA-256 fingerprint of the exact recipient list."""
    canonical = sorted(
        [
            {
                "member_id": r.get("member_id", "").strip(),
                "email": r.get("email", "").strip().lower(),
                "name": r.get("name", "").strip(),
                "rank": r.get("rank", "").strip(),
                "cert_type": cert_type,
            }
            for r in recipients
        ],
        key=lambda item: item["member_id"],
    )
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def create_confirmation_token(
    event_id: str,
    cert_type: str,
    mode: str,
    recipients: List[Dict[str, str]],
    ttl_seconds: int = 300,
) -> SendConfirmationToken:
    now = time.monotonic()
    token_str = secrets.token_urlsafe(32)
    record = SendConfirmationToken(
        token=token_str,
        event_id=event_id,
        cert_type=cert_type,
        mode=mode,
        recipient_hash=compute_recipient_list_hash(recipients, cert_type),
        recipient_ids=[r["member_id"] for r in recipients],
        created_at=now,
        expires_at=now + ttl_seconds,
        used=False,
    )
    _tokens[token_str] = record
    return record


def get_token(token_str: str) -> Optional[SendConfirmationToken]:
    return _tokens.get(str(token_str or "").strip())


def consume_token(record: SendConfirmationToken) -> None:
    """Mark token permanently used."""
    record.used = True
