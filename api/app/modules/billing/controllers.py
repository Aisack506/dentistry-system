from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import (
    get_billing_service,
    get_current_admin_user,
    get_current_patient,
)
from app.modules.billing.schemas import (
    AdminPaymentCreate,
    PatientBillingSummaryResponse,
    PaymentDecisionResponse,
    PaymentRejectRequest,
    PaymentReportCreate,
    PaymentResponse,
)
from app.modules.billing.services import BillingService
from app.modules.patients.models import Patient
from app.shared.enums import PaymentStatus


router = APIRouter(prefix="/billing", tags=["Billing"])


# --- PATIENT ENDPOINTS ---
@router.get("/me/summary", response_model=PatientBillingSummaryResponse)
async def get_my_billing_summary(
    status_filter: PaymentStatus | None = Query(default=None),
    patient: Patient = Depends(get_current_patient),
    service: BillingService = Depends(get_billing_service),
) -> PatientBillingSummaryResponse:
    """Returns the authenticated patient's account, charges, and payment history."""
    return await service.get_patient_summary(
        patient.id,
        status_filter=status_filter,
    )


@router.post(
    "/me/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def report_my_payment(
    payload: PaymentReportCreate,
    patient: Patient = Depends(get_current_patient),
    service: BillingService = Depends(get_billing_service),
) -> PaymentResponse:
    """Submits a patient-reported payment in PENDING status for admin review."""
    return await service.report_payment(patient.id, payload)


# --- ADMIN ENDPOINTS ---
@router.get(
    "/admin/payments",
    response_model=list[PaymentResponse],
    dependencies=[Depends(get_current_admin_user)],
)
async def list_payments_admin(
    patient_id: int | None = Query(default=None, gt=0),
    status_filter: PaymentStatus | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    service: BillingService = Depends(get_billing_service),
) -> list[PaymentResponse]:
    """Lists payments across patients, optionally filtered by patient or status."""
    return await service.list_payments_for_admin(
        patient_id=patient_id,
        status_filter=status_filter,
        offset=offset,
        limit=limit,
    )


@router.post(
    "/admin/payments",
    response_model=PaymentDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_admin_payment(
    payload: AdminPaymentCreate,
    admin=Depends(get_current_admin_user),
    service: BillingService = Depends(get_billing_service),
) -> PaymentDecisionResponse:
    """Records a payment directly as APPROVED and applies coverage."""
    return await service.create_admin_payment(admin.id, payload)


@router.post(
    "/admin/payments/{payment_id}/approve",
    response_model=PaymentDecisionResponse,
)
async def approve_payment(
    payment_id: int,
    admin=Depends(get_current_admin_user),
    service: BillingService = Depends(get_billing_service),
) -> PaymentDecisionResponse:
    """Approves a PENDING payment and settles eligible charges."""
    return await service.approve_payment(payment_id, admin.id)


@router.post(
    "/admin/payments/{payment_id}/reject",
    response_model=PaymentDecisionResponse,
)
async def reject_payment(
    payment_id: int,
    payload: PaymentRejectRequest,
    admin=Depends(get_current_admin_user),
    service: BillingService = Depends(get_billing_service),
) -> PaymentDecisionResponse:
    """Rejects a PENDING payment with a reason."""
    return await service.reject_payment(payment_id, admin.id, payload)


@router.get(
    "/admin/patients/{patient_id}/summary",
    response_model=PatientBillingSummaryResponse,
    dependencies=[Depends(get_current_admin_user)],
)
async def get_patient_billing_summary_admin(
    patient_id: int,
    status_filter: PaymentStatus | None = Query(default=None),
    service: BillingService = Depends(get_billing_service),
) -> PatientBillingSummaryResponse:
    """Returns billing account, charges, and payments for a specific patient."""
    return await service.get_patient_summary(
        patient_id,
        status_filter=status_filter,
    )