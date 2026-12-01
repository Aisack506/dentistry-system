from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
import re

VE_PHONE_RE = re.compile(r"^(?:\+?58|0)?((?:412|414|416|424|426|2\d\d)\d{7})$")
VE_DOCUMENT_ID_RE = re.compile(r"^([VEJPG])-?(\d{5,12})$")


class Register(BaseModel):
    full_name: str = Field(
        ...,
        min_length=3,
        max_length=180,
        title="Full Name",
        examples=["Juan Martínez"],
    )
    email: EmailStr = Field(..., max_length=255, examples=["juanmartinez@email.com"])
    phone: str = Field(
        ...,
        min_length=7,
        max_length=40,
        title="Phone",
        examples=["+584125550199"],
    )
    document_id: str = Field(
        ...,
        min_length=5,
        max_length=20,
        title="Document ID",
        examples=["V-28456789"],
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        title="Password",
        examples=["juanmartinez2016*"],
    )

    @field_validator("full_name", "password")
    @classmethod
    def not_empty_and_trimmed(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("The field cannot be empty")
        return stripped

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if " " in normalized:
            raise ValueError("Email cannot contain spaces")
        return normalized

    @field_validator("phone")
    @classmethod
    def validate_and_normalize_ve_phone(cls, value: str) -> str:
        cleaned = re.sub(r"[\s\-().]", "", value.strip())
        match = VE_PHONE_RE.match(cleaned)
        if not match:
            raise ValueError("Invalid Venezuelan phone number format")
        subscriber_number = match.group(1)
        return f"+58{subscriber_number}"

    @field_validator("document_id")
    @classmethod
    def validate_and_normalize_ve_document_id(cls, value: str) -> str:
        normalized = re.sub(r"\s+", "", value.strip().upper())
        match = VE_DOCUMENT_ID_RE.match(normalized)
        if not match:
            raise ValueError("Invalid Venezuelan document ID format")
        prefix, number = match.groups()
        return f"{prefix}-{number}"


class ReadRefreshToken(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    expires_at: datetime
    ip_address: str
    browser: str
    os: str
    device: str


class AdminReadRefreshToken(ReadRefreshToken):
    user_id: int
    revoked: bool
    token_jti: str

