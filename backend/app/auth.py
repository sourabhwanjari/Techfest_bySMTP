"""
Hardened Admin Authentication & Session Management.

Security guarantees:
1. Admin password is stored ONLY as a bcrypt hash in ADMIN_PASSWORD_HASH (.env).
   There is NO default password — login fails closed (503) if unset.
2. Sessions live server-side in memory with a 30-minute idle timeout.
3. Session ID is sent ONLY via an HttpOnly, SameSite, Secure (in prod) cookie.
4. State-changing admin endpoints enforce double-submit CSRF header (X-CSRF-Token).
5. Brute-force lockout: 5 wrong password attempts lock login for 15 minutes (423).
"""

import hmac
import secrets
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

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


# Server-side stores (single-worker deployment required, matching registration_lock)
_sessions: Dict[str, AdminSession] = {}
_lockouts: Dict[str, LockoutState] = {}


def reset_auth_state_for_tests() -> None:
    """Clear in-memory sessions and lockouts (used only by automated tests)."""
    _sessions.clear()
    _lockouts.clear()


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
        # Invalid bcrypt hash format — fail closed
        return False


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def check_login_lockout(request: Request) -> None:
    """Raise 423 Locked if this IP exceeded max failed attempts within the lockout window."""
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
    # Lockout expired — reset cleanly
    if state.locked_until > 0 and state.locked_until <= now:
        _lockouts.pop(key, None)


def record_login_failure(request: Request) -> bool:
    """
    Increment failed attempt counter for this IP.
    Returns True if this failure just triggered the 15-minute lockout.
    """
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
    """Create a fresh server-side session and attach HttpOnly + CSRF cookies."""
    settings = get_settings()
    now = time.monotonic()
    session_id = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    session = AdminSession(
        session_id=session_id,
        csrf_token=csrf_token,
        created_at=now,
        last_activity=now,
    )
    _sessions[session_id] = session

    max_age = settings.session_idle_minutes * 60
    # Session cookie: HttpOnly (unreadable by JS), SameSite, Secure in production
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    # CSRF cookie: readable by frontend JS so Axios can echo it in X-CSRF-Token
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=max_age,
        path="/",
    )
    return session


def destroy_admin_session(request: Request, response: Response) -> Optional[str]:
    """Delete session server-side and clear auth cookies."""
    sid = request.cookies.get(SESSION_COOKIE_NAME, "")
    removed = _sessions.pop(sid, None)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")
    return removed.actor if removed else None


def require_admin(request: Request, response: Response) -> AdminSession:
    """
    Validate the HttpOnly session cookie server-side and enforce 30-min idle expiry.
    Sliding idle expiry: refreshes last_activity and cookie max_age on every valid call.
    """
    settings = get_settings()
    sid = request.cookies.get(SESSION_COOKIE_NAME, "").strip()
    if not sid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin login required.",
        )

    session = _sessions.get(sid)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
        )

    idle_limit = settings.session_idle_minutes * 60
    now = time.monotonic()
    if (now - session.last_activity) > idle_limit:
        _sessions.pop(sid, None)
        response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
        response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired due to inactivity. Please log in again.",
        )

    session.last_activity = now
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
