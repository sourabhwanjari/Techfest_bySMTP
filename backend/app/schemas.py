"""
Pydantic models for request validation and API responses.

Validating strictly here guarantees bad data never reaches Google Sheets.
"""

import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


PHONE_PATTERN = re.compile(r"^[0-9+\-\s()]{7,20}$")
YEAR_OPTIONS = {"1st", "2nd", "3rd", "4th", "1", "2", "3", "4", "Other"}


def _clean_text(value: str) -> str:
    """Trim extra spaces from text fields."""
    return " ".join(value.strip().split())


class EventOut(BaseModel):
    """Public shape of an event returned from the Events Google Sheet tab."""

    event_id: str
    name: str
    description: str
    date: str
    time: str
    venue: str
    min_size: int = Field(ge=1, le=4)
    max_size: int = Field(ge=1, le=4)
    fee_inr: int = Field(default=0, ge=0)
    rules: str = ""
    instructions: str = ""
    registration_open: bool = True
    extra_questions: List[Dict[str, Any]] = Field(default_factory=list)


class MemberIn(BaseModel):
    """Details for one team member during registration."""

    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field(min_length=7, max_length=20)
    college: str = Field(min_length=2, max_length=120)
    branch: str = Field(min_length=2, max_length=80)
    year: str = Field(min_length=1, max_length=20)

    @field_validator("name", "college", "branch", "year")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = _clean_text(value)
        if not cleaned:
            raise ValueError("This field cannot be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = value.strip()
        if not PHONE_PATTERN.match(cleaned):
            raise ValueError("Enter a valid phone number (7 to 20 digits/symbols).")
        digits_only = re.sub(r"\D", "", cleaned)
        if len(digits_only) < 10:
            raise ValueError("Phone number must contain at least 10 digits.")
        return cleaned

    @field_validator("year")
    @classmethod
    def validate_year(cls, value: str) -> str:
        # Accept friendly labels like "1st Year" as well as "1st" / "1"
        normalized = value.replace(" Year", "").replace(" year", "").strip()
        if normalized not in YEAR_OPTIONS:
            raise ValueError("Year must be 1st, 2nd, 3rd, 4th, or Other.")
        return value


class RegistrationIn(BaseModel):
    """Payload submitted by the Register page."""

    model_config = ConfigDict(str_strip_whitespace=True)

    event_id: str = Field(min_length=1, max_length=50)
    team_name: str = Field(min_length=2, max_length=80)
    members: List[MemberIn] = Field(min_length=1, max_length=4)
    extra_answers: Dict[str, Any] = Field(default_factory=dict)
    utr: Optional[str] = Field(default=None, max_length=32)

    @field_validator("team_name")
    @classmethod
    def clean_team_name(cls, value: str) -> str:
        cleaned = _clean_text(value)
        if len(cleaned) < 2:
            raise ValueError("Team name must be at least 2 characters.")
        return cleaned

    @model_validator(mode="after")
    def check_duplicate_emails_in_team(self) -> "RegistrationIn":
        """Reject duplicate emails inside the same team submission."""
        seen = set()
        for member in self.members:
            if member.email in seen:
                raise ValueError(
                    f"Duplicate email inside team: {member.email}. "
                    "Every member must have a unique email."
                )
            seen.add(member.email)
        return self


class RegistrationOut(BaseModel):
    """Response returned after a team is saved successfully."""

    team_id: str
    event_id: str
    event_name: str
    team_name: str
    member_count: int
    leader_email: str
    payment_mode: str = "free"
    amount: int = 0
    payment_status: str = "verified"
    message: str


class RazorpayOrderOut(BaseModel):
    """Response from POST /api/payments/razorpay/order."""

    team_id: str
    event_id: str
    event_name: str
    team_name: str
    order_id: str
    amount_paise: int
    amount_inr: int
    currency: str = "INR"
    key_id: str


class RazorpayVerifyIn(BaseModel):
    """Payload sent from browser after Razorpay Checkout finishes."""

    team_id: str = Field(min_length=1, max_length=60)
    razorpay_order_id: str = Field(min_length=1, max_length=100)
    razorpay_payment_id: str = Field(min_length=1, max_length=100)
    razorpay_signature: str = Field(min_length=1, max_length=256)


class PaymentDecisionIn(BaseModel):
    """Admin manual Approve/Reject payload for upi_manual payments."""

    decision: str = Field(pattern="^(approve|reject)$")


class CertificateVerifyOut(BaseModel):
    """Public certificate verification payload — ONLY name, event, and position."""

    certificate_id: str
    name: str
    event: str
    position: str


class HealthOut(BaseModel):
    """Response for GET /api/health."""

    status: str
    sheets_connected: bool
    email_mode: str
    events_cached: bool
    detail: Optional[str] = None


# ------------------------------------------------------------------
# Admin schemas (Phase 4 & Phase 5)
# ------------------------------------------------------------------
class AdminLoginIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class AdminLoginOut(BaseModel):
    authenticated: bool = True
    csrf_token: str
    idle_minutes: int
    admin_email: str


class EventResultsIn(BaseModel):
    first_team_id: str = Field(default="", max_length=60)
    second_team_id: str = Field(default="", max_length=60)
    third_team_id: str = Field(default="", max_length=60)


class UnlockResultsIn(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class PrepareSendIn(BaseModel):
    event_id: str = Field(min_length=1, max_length=50)
    cert_type: str = Field(pattern="^(participation|winner)$")
    mode: str = Field(default="pending", pattern="^(pending|retry_failed)$")


class ConfirmSendIn(BaseModel):
    confirmation_token: str = Field(min_length=10, max_length=1024)
    password: str = Field(min_length=1, max_length=200)


class MemberUpdateIn(BaseModel):
    attended: Optional[str] = None  # "yes" or "no"
    position: Optional[str] = Field(default=None, max_length=50)

    @field_validator("attended")
    @classmethod
    def validate_attended(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip().lower()
        if normalized not in {"yes", "no", "true", "false"}:
            raise ValueError("attended must be 'yes' or 'no'.")
        return "yes" if normalized in {"yes", "true"} else "no"


class TestEmailIn(BaseModel):
    event_id: str = Field(min_length=1, max_length=50)
    mail_type: str = Field(pattern="^(confirmation|guidelines|certificate)$")


class RetryFailedIn(BaseModel):
    event_id: str = Field(min_length=1, max_length=50)
    mail_type: str = Field(pattern="^(confirmation|guidelines|certificate)$")
