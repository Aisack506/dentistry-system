from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import (
    BillingSourceType,
    BillingTargetType,
    PaymentCoverageStatus,
    PaymentMethod,
    PaymentStatus,
)


class PaymentReportCreate(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0.00"), max_digits=10, decimal_places=2)
    payment_method: PaymentMethod
    reference_code: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class AdminPaymentCreate(PaymentReportCreate):
    patient_id: int = Field(..., gt=0)


class PaymentRejectRequest(BaseModel):
    rejection_reason: str = Field(..., min_length=1, max_length=500)


class PaymentAllocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    payment_id: int
    patient_id: int
    target_type: BillingTargetType
    billing_charge_id: int | None = None
    amount: Decimal
    created_at: datetime


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    recorded_by_admin_id: int | None = None
    reviewed_by_admin_id: int | None = None
    amount: Decimal
    payment_method: PaymentMethod
    status: PaymentStatus
    reference_code: str | None = None
    notes: str | None = None
    rejection_reason: str | None = None
    paid_at: datetime | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    allocations: list[PaymentAllocationResponse] = Field(default_factory=list)


class BillingChargeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    source_type: BillingSourceType
    source_id: int
    description: str
    amount: Decimal
    coverage_status: PaymentCoverageStatus
    paid_at: datetime | None = None
    created_at: datetime


class PatientAccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    total_charges: Decimal
    total_paid: Decimal
    balance_due: Decimal
    credit_balance: Decimal
    updated_at: datetime


class PatientBillingSummaryResponse(BaseModel):
    patient_id: int
    account: PatientAccountResponse
    unpaid_charges: list[BillingChargeResponse] = Field(default_factory=list)
    paid_charges: list[BillingChargeResponse] = Field(default_factory=list)
    payments: list[PaymentResponse] = Field(default_factory=list)


class PaymentDecisionResponse(BaseModel):
    payment: PaymentResponse
    account: PatientAccountResponse