from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import TreatmentPlanItemStatus, TreatmentPlanStatus


class TreatmentPlanItemCreate(BaseModel):
    procedure_id: int = Field(gt=0)
    specialty_id: int = Field(gt=0)
    odontogram_entry_id: int | None = Field(default=None, gt=0)
    quantity: int = Field(default=1, ge=1)
    unit_price: Decimal = Field(gt=Decimal("0.00"), max_digits=10, decimal_places=2)


class TreatmentPlanItemUpdate(BaseModel):
    quantity: int | None = Field(default=None, ge=1)
    unit_price: Decimal | None = Field(default=None, gt=Decimal("0.00"), max_digits=10, decimal_places=2)
    odontogram_entry_id: int | None = Field(default=None, gt=0)
    clinical_status: TreatmentPlanItemStatus | None = None


class TreatmentPlanItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    treatment_plan_id: int
    procedure_id: int
    specialty_id: int
    odontogram_entry_id: int | None
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    clinical_status: TreatmentPlanItemStatus
    created_at: datetime
    updated_at: datetime


class TreatmentPlanCreate(BaseModel):
    patient_id: int = Field(gt=0)
    status: TreatmentPlanStatus = TreatmentPlanStatus.ACTIVE
    items: list[TreatmentPlanItemCreate] = Field(min_length=1)


class TreatmentPlanStatusUpdate(BaseModel):
    status: TreatmentPlanStatus


class TreatmentPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    created_by_doctor_id: int
    status: TreatmentPlanStatus
    total_amount: Decimal
    items: list[TreatmentPlanItemResponse] = []
    created_at: datetime
    updated_at: datetime