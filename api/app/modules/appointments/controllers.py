from fastapi import APIRouter, Depends, Query, status
from app.modules.auth.models import User

from app.core.dependencies import (
    get_appointment_service,
    get_current_admin_user,
    get_current_patient,
)
from app.modules.appointments.schemas import (
    AppointmentRequestCreate,
    AppointmentResponse,
    AppointmentScheduleUpdate,
    AppointmentUpdate,
)
from app.modules.appointments.services import AppointmentService
from app.modules.patients.models import Patient
from app.shared.enums import AppointmentStatus


router = APIRouter(prefix="/appointments", tags=["Appointments"])


# --- PATIENT ENDPOINTS ---
@router.post(
    "/me/requests",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_my_appointment_request(
    payload: AppointmentRequestCreate,
    patient: Patient = Depends(get_current_patient),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    """Creates a new appointment request in REQUESTED status for the patient."""
    return await service.request_appointment(patient.id, payload)


@router.get("/me", response_model=list[AppointmentResponse])
async def list_my_appointments(
    status_filter: AppointmentStatus | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    patient: Patient = Depends(get_current_patient),
    service: AppointmentService = Depends(get_appointment_service),
) -> list[AppointmentResponse]:
    """Lists appointments belonging to the authenticated patient."""
    return await service.list_patient_appointments(
        patient.id,
        status_filter=status_filter,
        offset=offset,
        limit=limit,
    )


@router.patch("/me/{appointment_id}/cancel", response_model=AppointmentResponse)
async def cancel_my_appointment(
    appointment_id: int,
    patient: Patient = Depends(get_current_patient),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    """Cancels an appointment owned by the authenticated patient."""
    return await service.cancel_patient_appointment(appointment_id, patient.id)


# --- ADMIN ENDPOINTS ---
@router.get(
    "/admin/requested",
    response_model=list[AppointmentResponse],
    dependencies=[Depends(get_current_admin_user)],
)
async def list_requested_appointments_admin(
    specialty_id: int | None = Query(default=None, gt=0),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    service: AppointmentService = Depends(get_appointment_service),
) -> list[AppointmentResponse]:
    """Lists appointments waiting in REQUESTED status for admin review."""
    return await service.list_requested_appointments(
        specialty_id=specialty_id,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/admin",
    response_model=list[AppointmentResponse],
    dependencies=[Depends(get_current_admin_user)],
)
async def list_all_appointments_admin(
    patient_id: int | None = Query(default=None, gt=0),
    doctor_id: int | None = Query(default=None, gt=0),
    status_filter: AppointmentStatus | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    service: AppointmentService = Depends(get_appointment_service),
) -> list[AppointmentResponse]:
    """Lists appointments across the clinic with optional filters."""
    return await service.list_all_appointments(
        patient_id=patient_id,
        doctor_id=doctor_id,
        status_filter=status_filter,
        offset=offset,
        limit=limit,
    )


@router.patch(
    "/admin/{appointment_id}/accept",
    response_model=AppointmentResponse,
)
async def accept_and_assign_appointment_admin(
    appointment_id: int,
    payload: AppointmentScheduleUpdate,
    admin: User = Depends(get_current_admin_user),
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    """Accepts a REQUESTED appointment, assigns doctor and schedule, and registers billing."""
    return await service.accept_and_assign_appointment(
        appointment_id,
        admin.id,
        payload,
    )


@router.patch(
    "/admin/{appointment_id}",
    response_model=AppointmentResponse,
    dependencies=[Depends(get_current_admin_user)],
)
async def update_appointment_admin(
    appointment_id: int,
    payload: AppointmentUpdate,
    service: AppointmentService = Depends(get_appointment_service),
) -> AppointmentResponse:
    """Updates appointment fields, doctor, schedule, status, or billing charge."""
    return await service.update_appointment(appointment_id, payload)