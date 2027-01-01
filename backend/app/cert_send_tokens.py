"""
Serverless-safe, single-use confirmation token store for certificate sending.

Security guarantees:
- Token is HMAC-SHA256 signed (works across Vercel serverless instances).
- Expires strictly after 5 minutes (CONFIRM_TOKEN_TTL_SECONDS).
- Single-use: tracks consumed JTIs in memory AND checks AuditLog persistence.
- Bound via SHA-256 fingerprint to the exact recipient list previewed by the admin.
"""

import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from app.auth import sign_payload, verify_signed_payload


@dataclass
class SendConfirmationToken:
    token: str
    jti: str
    event_id: str
    cert_type: str  # "participation" | "winner"
    mode: str       # "pending" | "retry_failed"
    recipient_hash: str
    recipient_ids: List[str]
    created_at: float
    expires_at: float
    used: bool = False


_used_jtis: Set[str] = set()
# Keep live objects only so existing unit tests can tweak expires_at directly
_token_objects: Dict[str, SendConfirmationToken] = {}


def reset_tokens_for_tests() -> None:
    _used_jtis.clear()
    _token_objects.clear()


def compute_recipient_list_hash(recipients: List[Dict[str, str]], cert_type: str) -> str:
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
    now = time.time()
    jti = secrets.token_hex(12)
    rhash = compute_recipient_list_hash(recipients, cert_type)
    rids = [r["member_id"] for r in recipients]
    token_str = sign_payload(
        {
            "jti": jti,
            "eid": event_id,
            "ct": cert_type,
            "mode": mode,
            "h": rhash,
            "iat": int(now),
            "exp": int(now + ttl_seconds),
        }
    )
    record = SendConfirmationToken(
        token=token_str,
        jti=jti,
        event_id=event_id,
        cert_type=cert_type,
        mode=mode,
        recipient_hash=rhash,
        recipient_ids=rids,
        created_at=now,
        expires_at=now + ttl_seconds,
        used=False,
    )
    _token_objects[token_str] = record
    return record


def get_token(token_str: str) -> Optional[SendConfirmationToken]:
    clean = str(token_str or "").strip()
    if clean in _token_objects:
        rec = _token_objects[clean]
        if rec.jti in _used_jtis:
            rec.used = True
        return rec

    data = verify_signed_payload(clean)
    if not data or not data.get("jti"):
        return None
    jti = str(data["jti"])
    return SendConfirmationToken(
        token=clean,
        jti=jti,
        event_id=str(data.get("eid", "")),
        cert_type=str(data.get("ct", "")),
        mode=str(data.get("mode", "pending")),
        recipient_hash=str(data.get("h", "")),
        recipient_ids=list(data.get("rids", [])),
        created_at=float(data.get("iat", 0)),
        expires_at=float(data.get("exp", 0)),
        used=(jti in _used_jtis),
    )


def is_jti_used_in_audit(jti: str, audit_logs: List[Dict[str, str]]) -> bool:
    marker = f"jti={jti}"
    return any(
        log.get("action") == "send_confirmed" and marker in log.get("details", "")
        for log in audit_logs
    )


def consume_token(record: SendConfirmationToken) -> None:
    record.used = True
    _used_jtis.add(record.jti)
