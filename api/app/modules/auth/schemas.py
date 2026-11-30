from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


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
        examples=["+58 412-5550199"],
    )
    document_id: str = Field(
        ...,
        min_length=4,
        max_length=50,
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

    @field_validator("full_name", "phone", "document_id", "password")
    @classmethod
    def not_empty_and_trimmed(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("The field cannot be empty")
        return stripped

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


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

