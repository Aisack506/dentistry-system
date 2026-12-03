from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field
from app.shared.enums import (
    AppointmentOrigin,
    AppointmentStatus,
    ReminderChannel,
    ReminderStatus,
    ReminderType,
    TriagePriority,
)


class AppointmentRequestCreate(BaseModel):
    specialty_id: int = Field(..., gt=0)
    procedure_id: int | None = Field(default=None, gt=0)
    origin: AppointmentOrigin = AppointmentOrigin.PATIENT_REQUEST
    requested_by_doctor_id: int | None = Field(default=None, gt=0)
    treatment_plan_item_id: int | None = Field(default=None, gt=0)
    patient_notes: str | None = None
    triage_priority: TriagePriority | None = None
    triage_summary: str | None = None


class AppointmentScheduleUpdate(BaseModel):
    doctor_id: int | None = Field(default=None, gt=0)
    procedure_id: int | None = Field(default=None, gt=0)
    scheduled_start_at: datetime
    scheduled_end_at: datetime | None = None
    charge_amount: Decimal | None = Field(default=None, gt=Decimal("0.00"), max_digits=10, decimal_places=2)
    charge_description: str | None = Field(default=None, max_length=255)


class AppointmentStatusUpdate(BaseModel):
    status: AppointmentStatus

class AppointmentUpdate(BaseModel):
    doctor_id: int | None = Field(default=None, gt=0)
    procedure_id: int | None = Field(default=None, gt=0)
    scheduled_start_at: datetime | None = None
    scheduled_end_at: datetime | None = None
    status: AppointmentStatus | None = None
    patient_notes: str | None = None
    triage_priority: TriagePriority | None = None
    triage_summary: str | None = None
    charge_amount: Decimal | None = Field(
        default=None,
        gt=Decimal("0.00"),
        max_digits=10,
        decimal_places=2,
    )
    charge_description: str | None = Field(default=None, max_length=255)

class AppointmentReminderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    appointment_id: int
    reminder_type: ReminderType
    channel: ReminderChannel
    status: ReminderStatus
    sent_at: datetime | None = None
    responded_at: datetime | None = None


class AppointmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    specialty_id: int
    procedure_id: int | None = None
    doctor_id: int | None = None
    origin: AppointmentOrigin
    requested_by_doctor_id: int | None = None
    confirmed_by_admin_id: int | None = None
    treatment_plan_item_id: int | None = None
    status: AppointmentStatus
    scheduled_start_at: datetime | None = None
    scheduled_end_at: datetime | None = None
    patient_notes: str | None = None
    triage_priority: TriagePriority | None = None
    triage_summary: str | None = None
    created_at: datetime
    updated_at: datetime
    reminders: list[AppointmentReminderResponse] = Field(default_factory=list)