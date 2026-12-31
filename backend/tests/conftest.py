"""Shared pytest configuration: console emails, bcrypt test hash, clean session state."""

import bcrypt
import pytest

from app.auth import reset_auth_state_for_tests
from app.cert_send_tokens import reset_tokens_for_tests
from app.config import get_settings

TEST_ADMIN_PASSWORD = "TestAdmin#Strong2027"
_TEST_ADMIN_HASH = bcrypt.hashpw(
    TEST_ADMIN_PASSWORD.encode("utf-8"), bcrypt.gensalt(rounds=4)
).decode("utf-8")


@pytest.fixture(autouse=True)
def safe_test_settings(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "email_mode", "console")
    monkeypatch.setattr(settings, "confirmation_leader_only", False)
    monkeypatch.setattr(settings, "payment_mode", "razorpay")
    monkeypatch.setattr(settings, "razorpay_key_id", "rzp_test_dummy")
    monkeypatch.setattr(settings, "razorpay_key_secret", "test_secret_123")
    monkeypatch.setattr(settings, "razorpay_webhook_secret", "webhook_secret_456")
    monkeypatch.setattr(settings, "admin_password_hash", _TEST_ADMIN_HASH)
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "confirm_token_ttl_seconds", 300)
    monkeypatch.setattr(settings, "daily_email_limit", 400)
    reset_auth_state_for_tests()
    reset_tokens_for_tests()
    from app.limiter import limiter
    limiter.reset()
