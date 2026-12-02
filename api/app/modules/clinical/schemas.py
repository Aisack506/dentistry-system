import re
from dataclasses import dataclass
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.modules.auth.models import User
from app.shared.enums import OdontogramEntryType, ToothSurface, UserRole

# Dientes FDI válidos: permanentes (11-18, 21-28, 31-38, 41-48) y temporales (51-55, 61-65, 71-75, 81-85)
_FDI_TOOTH_REGEX = re.compile(r"^(?:[1-4][1-8]|[5-8][1-5])$")

@dataclass(frozen=True)
class ClinicalActor:
    user: User
    doctor_id: int | None

    @property
    def is_admin(self) -> bool:
        return self.user.role == UserRole.ADMIN

class PrescriptionItem(BaseModel):
    medication: str = Field(..., min_length=1, max_length=160)
    dosage: str = Field(..., min_length=1, max_length=100)
    frequency: str = Field(..., min_length=1, max_length=120)
    duration: str | None = Field(default=None, max_length=120)
    route: str | None = Field(default="oral", max_length=60)
    instructions: str | None = Field(default=None, max_length=500)


# ODONTOGRAM ENTRIES
class OdontogramEntryCreate(BaseModel):
    patient_id: int = Field(..., gt=0)
    appointment_id: int | None = Field(default=None, gt=0)
    doctor_id: int = Field(..., gt=0)
    tooth_fdi: str = Field(..., min_length=2, max_length=2)
    tooth_surface: ToothSurface
    entry_type: OdontogramEntryType
    condition_code: str = Field(..., min_length=1, max_length=80)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("tooth_fdi")
    @classmethod
    def validate_tooth_fdi(cls, value: str) -> str:
        normalized = value.strip()
        if not _FDI_TOOTH_REGEX.match(normalized):
            raise ValueError("Invalid FDI tooth code (expected 11-18, 21-28, 31-38, 41-48 or 51-55, 61-65, 71-75, 81-85)")
        return normalized


class OdontogramEntryUpdate(BaseModel):
    tooth_fdi: str | None = Field(default=None, min_length=2, max_length=2)
    tooth_surface: ToothSurface | None = None
    entry_type: OdontogramEntryType | None = None
    condition_code: str | None = Field(default=None, min_length=1, max_length=80)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("tooth_fdi")
    @classmethod
    def validate_tooth_fdi(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not _FDI_TOOTH_REGEX.match(normalized):
            raise ValueError("Invalid FDI tooth code (expected 11-18, 21-28, 31-38, 41-48 or 51-55, 61-65, 71-75, 81-85)")
        return normalized


class OdontogramEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    appointment_id: int | None = None
    doctor_id: int
    tooth_fdi: str
    tooth_surface: ToothSurface
    entry_type: OdontogramEntryType
    condition_code: str
    notes: str | None = None
    recorded_at: datetime


# CLINICAL NOTES
class ClinicalNoteCreate(BaseModel):
    appointment_id: int = Field(..., gt=0)
    patient_id: int = Field(..., gt=0)
    doctor_id: int = Field(..., gt=0)
    evolution_note: str = Field(..., min_length=1, max_length=5000)


class ClinicalNoteUpdate(BaseModel):
    evolution_note: str = Field(..., min_length=1, max_length=5000)


class ClinicalNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    appointment_id: int
    patient_id: int
    doctor_id: int
    evolution_note: str
    created_at: datetime


# PRESCRIPTIONS
class PrescriptionCreate(BaseModel):
    appointment_id: int = Field(..., gt=0)
    patient_id: int = Field(..., gt=0)
    doctor_id: int = Field(..., gt=0)
    items: list[PrescriptionItem] = Field(..., min_length=1)


class PrescriptionUpdate(BaseModel):
    items: list[PrescriptionItem] = Field(..., min_length=1)


class PrescriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    appointment_id: int
    patient_id: int
    doctor_id: int
    items: list[PrescriptionItem]
    issued_at: datetime