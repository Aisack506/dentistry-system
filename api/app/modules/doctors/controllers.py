from datetime import date, timedelta
from typing import Annotated
from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import (
    get_current_active_user,
    get_current_admin_user,
    get_current_doctor,
    get_doctor_service,
)
from app.modules.auth.models import User
from app.modules.doctors.schemas import (
    DoctorAvailabilityResponse,
    DoctorCreate,
    DoctorProfileUpdate,
    DoctorResponse,
    DoctorScheduleItem,
    DoctorScheduleResponse,
    DoctorUpdate,
    ScheduleExceptionCreate,
    ScheduleExceptionResponse,
)
from app.modules.doctors.services import DoctorService

router = APIRouter(prefix="/doctors", tags=["Doctors"])


@router.get(
    "/me",
    response_model=DoctorResponse,
    summary="Get current doctor profile",
)
async def get_my_doctor_profile(
    current_user: Annotated[User, Depends(get_current_doctor)],
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.get_doctor_by_user_id(current_user.id)


@router.patch(
    "/me",
    response_model=DoctorResponse,
    summary="Update current doctor own profile",
)
async def update_my_doctor_profile(
    payload: DoctorProfileUpdate,
    current_user: Annotated[User, Depends(get_current_doctor)],
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.update_my_profile(current_user.id, payload)


@router.post(
    "",
    response_model=DoctorResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
    summary="Create a doctor profile (Admin)",
)
async def create_doctor(
    payload: DoctorCreate,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.create_doctor_profile(payload, commit=True)


@router.get(
    "",
    response_model=list[DoctorResponse],
    dependencies=[Depends(get_current_active_user)],
    summary="List doctors",
)
async def list_doctors(
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    only_active: bool = Query(default=False),
    specialty_id: int | None = Query(default=None, gt=0),
):
    return await doctor_service.list_doctors(
        skip=skip,
        limit=limit,
        only_active=only_active,
        specialty_id=specialty_id,
    )


@router.post(
    "/exceptions/global",
    response_model=ScheduleExceptionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
    summary="Create a global schedule exception for all doctors (Admin)",
)
async def create_global_schedule_exception(
    payload: ScheduleExceptionCreate,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.create_exception(payload, doctor_id=None, commit=True)


@router.delete(
    "/exceptions/{exception_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin_user)],
    summary="Delete a schedule exception by ID (Admin)",
)
async def delete_schedule_exception(
    exception_id: int,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    await doctor_service.delete_exception(exception_id, commit=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{doctor_id}",
    response_model=DoctorResponse,
    dependencies=[Depends(get_current_active_user)],
    summary="Get doctor by ID",
)
async def get_doctor_by_id(
    doctor_id: int,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.get_doctor(doctor_id)


@router.patch(
    "/{doctor_id}",
    response_model=DoctorResponse,
    dependencies=[Depends(get_current_admin_user)],
    summary="Update doctor profile (Admin)",
)
async def update_doctor(
    doctor_id: int,
    payload: DoctorUpdate,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.update_doctor(doctor_id, payload)


@router.get(
    "/{doctor_id}/schedules",
    response_model=list[DoctorScheduleResponse],
    dependencies=[Depends(get_current_active_user)],
    summary="List weekly schedules for a doctor",
)
async def list_doctor_schedules(
    doctor_id: int,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.get_schedules(doctor_id)


@router.post(
    "/{doctor_id}/schedules",
    response_model=DoctorScheduleResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
    summary="Add a weekly schedule block (Admin)",
)
async def add_doctor_schedule(
    doctor_id: int,
    payload: DoctorScheduleItem,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.add_schedule(doctor_id, payload, commit=True)


@router.put(
    "/{doctor_id}/schedules",
    response_model=list[DoctorScheduleResponse],
    dependencies=[Depends(get_current_admin_user)],
    summary="Replace full weekly schedule for a doctor (Admin)",
)
async def replace_doctor_schedules(
    doctor_id: int,
    payload: list[DoctorScheduleItem],
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.replace_schedules(doctor_id, payload, commit=True)


@router.get(
    "/{doctor_id}/exceptions",
    response_model=list[ScheduleExceptionResponse],
    dependencies=[Depends(get_current_active_user)],
    summary="List schedule exceptions for a doctor (including global exceptions)",
)
async def list_doctor_exceptions(
    doctor_id: int,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
):
    effective_start = start_date or date.today()
    effective_end = end_date or (effective_start + timedelta(days=13))
    return await doctor_service.list_exceptions(doctor_id, effective_start, effective_end)


@router.post(
    "/{doctor_id}/exceptions",
    response_model=ScheduleExceptionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
    summary="Create a schedule exception for a specific doctor (Admin)",
)
async def create_doctor_schedule_exception(
    doctor_id: int,
    payload: ScheduleExceptionCreate,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    return await doctor_service.create_exception(payload, doctor_id=doctor_id, commit=True)


@router.delete(
    "/{doctor_id}/exceptions/{exception_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin_user)],
    summary="Delete a schedule exception for a specific doctor (Admin)",
)
async def delete_doctor_schedule_exception(
    doctor_id: int,
    exception_id: int,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
):
    await doctor_service.delete_exception(exception_id, doctor_id=doctor_id, commit=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{doctor_id}/availability",
    response_model=DoctorAvailabilityResponse,
    dependencies=[Depends(get_current_active_user)],
    summary="Get doctor available slots for a date range (default: next 14 days)",
)
async def get_doctor_availability(
    doctor_id: int,
    doctor_service: Annotated[DoctorService, Depends(get_doctor_service)],
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    duration_minutes: int = Query(..., gt=0),
    step_minutes: int = Query(default=15, gt=0),
):
    effective_start = start_date or date.today()
    effective_end = end_date or (effective_start + timedelta(days=13))
    return await doctor_service.get_availability(
        doctor_id,
        effective_start,
        effective_end,
        duration_minutes=duration_minutes,
        step_minutes=step_minutes,
    )