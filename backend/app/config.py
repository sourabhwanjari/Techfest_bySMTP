"""
Application configuration loaded from environment variables (.env).

Keeping all settings in one file makes it easy to change secrets,
event details, and modes without hunting through the codebase.
"""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App & CORS
    app_name: str = "Tech Fest Registration API"
    environment: str = "development"
    frontend_url: str = "http://localhost:5173,http://127.0.0.1:5173"
    frontend_public_url: str = "http://localhost:5173"

    # Event details (used in emails and certificates)
    fest_name: str = "Techkruti"
    college_name: str = "TGPCET, Nagpur"
    fest_date: str = "12/3/2027"
    organiser_name: str = "Department of CSE (DATA SCIENCE)"
    organiser_contact: str = "Sourabh Wanjari - 9021923172 | hackthonfromds@gmail.com"

    # Google Sheets settings
    google_sheet_id: str = ""
    google_service_account_file: str = ""
    google_service_account_json: str = ""
    events_cache_ttl_seconds: int = 60

    # Admin auth settings (NO default password — set ADMIN_PASSWORD_HASH in .env)
    admin_password_hash: str = ""
    session_secret: str = ""
    admin_email: str = "hackthonfromds@gmail.com"
    session_idle_minutes: int = 30
    cookie_secure: bool = False  # Set true in production (HTTPS)!
    cookie_samesite: str = "lax"
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15

    # Certificate sending controls
    confirm_token_ttl_seconds: int = 300  # 5 minutes single-use token
    daily_email_limit: int = 400

    # Email settings: console | smtp | gmail_api
    email_mode: str = "smtp"
    from_name: str = "Techkruti Team"
    # false = send confirmation email individually to EVERY member (no CC)
    confirmation_leader_only: bool = False

    # Payment settings: razorpay | upi_manual
    payment_mode: str = "razorpay"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    upi_id: str = ""
    upi_name: str = "Techkruti TGPCET"

    # SMTP mode settings (Gmail App Password recommended)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = "hackthonfromds@gmail.com"
    smtp_password: str = ""
    smtp_from_email: str = "hackthonfromds@gmail.com"

    # Gmail API mode settings
    gmail_sender: str = "hackthonfromds@gmail.com"
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_refresh_token: str = ""

    # Rate limits (slowapi syntax)
    register_rate_limit: str = "10/minute"
    login_rate_limit: str = "5/minute"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins(self) -> List[str]:
        """Parse comma-separated FRONTEND_URL into a clean list."""
        return [
            origin.strip().rstrip("/")
            for origin in self.frontend_url.split(",")
            if origin.strip()
        ]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is read only once."""
    return Settings()
