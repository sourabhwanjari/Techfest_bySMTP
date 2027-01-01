"""
Hardened, Serverless-Safe Admin Authentication & Session Management.

Security guarantees:
1. Admin password is stored ONLY as a bcrypt hash in ADMIN_PASSWORD_HASH (.env).
   There is NO default password — login fails closed (503) if unset.
2. Sessions use HMAC-SHA256 signed payloads inside an HttpOnly, SameSite, Secure
   (in prod) cookie, so they work identically across Vercel serverless instances
   AND single-worker servers, with a strict 30-minute sliding idle timeout.
3. State-changing admin endpoints enforce double-submit CSRF header (X-CSRF-Token).
4. Brute-force lockout: 5 wrong password attempts lock login for 15 minutes (423).
"""

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass
from typing import Dict, Optional, Set

import bcrypt
from fastapi import Depends, HTTPException, Request, Response, status

from app.config import get_settings

SESSION_COOKIE_NAME = "tf_session"
CSRF_COOKIE_NAME = "tf_csrf"
CSRF_HEADER_NAME = "x-csrf-token"


@dataclass
class AdminSession:
    session_id: str
    csrf_token: str
    created_at: float
    last_activity: float
    actor: str = "admin"


@dataclass
class LockoutState:
    failed_attempts: int = 0
    locked_until: float = 0.0


# In-memory revocation & brute-force lockout stores (plus HMAC-signed stateless cookie)
_revoked_sessions: Set[str] = set()
_lockouts: Dict[str, LockoutState] = {}


def reset_auth_state_for_tests() -> None:
    """Clear in-memory revoked sessions and lockouts (used only by automated tests)."""
    _revoked_sessions.clear()
    _lockouts.clear()


def get_signing_key() -> bytes:
    """Return server HMAC signing key (SESSION_SECRET or derived from ADMIN_PASSWORD_HASH)."""
    cfg = get_settings()
    if cfg.session_secret.strip():
        return cfg.session_secret.strip().encode("utf-8")
    if cfg.admin_password_hash.strip():
        return hashlib.sha256(
            f"tf-session:{cfg.admin_password_hash.strip()}".encode("utf-8")
        ).digest()
    raise RuntimeError("Neither SESSION_SECRET nor ADMIN_PASSWORD_HASH is configured.")


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def sign_payload(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = _b64u_encode(raw)
    sig = hmac.new(get_signing_key(), b64.encode("ascii"), hashlib.sha256).digest()
    return f"{b64}.{_b64u_encode(sig)}"


def verify_signed_payload(token: str) -> Optional[dict]:
    if not token or "." not in token:
        return None
    b64, sig_b64 = token.rsplit(".", 1)
    try:
        expected_sig = _b64u_encode(
            hmac.new(get_signing_key(), b64.encode("ascii"), hashlib.sha256).digest()
        )
        if not hmac.compare_digest(expected_sig, sig_b64):
            return None
        return json.loads(_b64u_decode(b64).decode("utf-8"))
    except Exception:
        return None


def _set_session_cookies(response: Response, session: AdminSession) -> None:
    settings = get_settings()
    max_age = settings.session_idle_minutes * 60
    signed_cookie = sign_payload(
        {
            "sid": session.session_id,
            "csrf": session.csrf_token,
            "iat": int(session.created_at),
            "last": int(session.last_activity),
            "actor": session.actor,
        }
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=signed_cookie,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=session.csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )


def verify_admin_password(plain_password: str) -> bool:
    """
    Verify plaintext password against bcrypt ADMIN_PASSWORD_HASH in constant time.
    Raises RuntimeError if ADMIN_PASSWORD_HASH is not configured.
    """
    stored_hash = get_settings().admin_password_hash.strip()
    if not stored_hash:
        raise RuntimeError(
            "ADMIN_PASSWORD_HASH is not configured in backend/.env. "
            "Run `python scripts/hash_password.py` to generate one."
        )
    if not plain_password:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            stored_hash.encode("utf-8"),
        )
    except ValueError:
        return False


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def check_login_lockout(request: Request) -> None:
    key = _client_key(request)
    state = _lockouts.get(key)
    if not state:
        return
    now = time.monotonic()
    if state.locked_until > now:
        remaining_sec = int(state.locked_until - now) + 1
        remaining_min = max(1, (remaining_sec + 59) // 60)
        raise HTTPException(
            status_code=status.HTTP_423_LOCKED,
            detail=f"Too many failed login attempts. Try again in {remaining_min} minute(s).",
        )
    if state.locked_until > 0 and state.locked_until <= now:
        _lockouts.pop(key, None)


def record_login_failure(request: Request) -> bool:
    settings = get_settings()
    key = _client_key(request)
    state = _lockouts.setdefault(key, LockoutState())
    state.failed_attempts += 1
    if state.failed_attempts >= settings.login_max_attempts:
        state.locked_until = time.monotonic() + (settings.login_lockout_minutes * 60)
        return True
    return False


def clear_login_failures(request: Request) -> None:
    _lockouts.pop(_client_key(request), None)


def create_admin_session(response: Response) -> AdminSession:
    now = time.time()
    session = AdminSession(
        session_id=secrets.token_urlsafe(24),
        csrf_token=secrets.token_urlsafe(24),
        created_at=now,
        last_activity=now,
    )
    _set_session_cookies(response, session)
    return session


def destroy_admin_session(request: Request, response: Response) -> Optional[str]:
    cookie_val = request.cookies.get(SESSION_COOKIE_NAME, "").strip()
    data = verify_signed_payload(cookie_val)
    if data and data.get("sid"):
        _revoked_sessions.add(str(data["sid"]))
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")
    return str(data.get("actor", "admin")) if data else None


def require_admin(request: Request, response: Response) -> AdminSession:
    """Validate HMAC-signed HttpOnly session cookie and enforce 30-min idle expiry."""
    settings = get_settings()
    cookie_val = request.cookies.get(SESSION_COOKIE_NAME, "").strip()
    if not cookie_val:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin login required.",
        )

    data = verify_signed_payload(cookie_val)
    if not data or not data.get("sid") or not data.get("csrf"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
        )

    sid = str(data["sid"])
    if sid in _revoked_sessions:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session logged out. Please log in again.",
        )

    idle_limit = settings.session_idle_minutes * 60
    now = time.time()
    last = float(data.get("last", 0))
    if (now - last) > idle_limit:
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
        response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired due to inactivity. Please log in again.",
        )

    session = AdminSession(
        session_id=sid,
        csrf_token=str(data["csrf"]),
        created_at=float(data.get("iat", now)),
        last_activity=now,
        actor=str(data.get("actor", "admin")),
    )
    # Refresh sliding idle timestamp on valid activity
    _set_session_cookies(response, session)
    return session


def require_admin_csrf(
    request: Request,
    session: AdminSession = Depends(require_admin),
) -> AdminSession:
    """Enforce X-CSRF-Token header on state-changing admin requests."""
    if request.method.upper() in {"POST", "PATCH", "PUT", "DELETE"}:
        header_token = request.headers.get(CSRF_HEADER_NAME, "").strip()
        if not header_token or not hmac.compare_digest(header_token, session.csrf_token):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed. Please refresh and try again.",
            )
    return session
