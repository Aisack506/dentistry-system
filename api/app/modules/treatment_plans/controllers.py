from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.dependencies import (
    get_current_active_user,
    get_current_doctor,
    get_current_patient,
    get_treatment_plan_service,
)
from app.core.exceptions import ServiceError
from app.modules.auth.models import User
from app.modules.treatment_plans.schemas import (
    TreatmentPlanCreate,
    TreatmentPlanItemCreate,
    TreatmentPlanItemResponse,
    TreatmentPlanItemUpdate,
    TreatmentPlanResponse,
    TreatmentPlanStatusUpdate,
)
from app.modules.treatment_plans.services import TreatmentPlanService
from app.shared.enums import TreatmentPlanStatus, UserRole

router = APIRouter(prefix="/treatment-plans", tags=["Treatment Plans"])


@router.get("/me", response_model=list[TreatmentPlanResponse])
async def list_my_treatment_plans(
    status_filter: TreatmentPlanStatus | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    current_patient: User = Depends(get_current_patient),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> list[TreatmentPlanResponse]:
    return await service.list_patient_plans_by_user(
        current_patient.id,
        status_filter=status_filter,
        offset=offset,
        limit=limit,
    )


@router.get("/me/active/items", response_model=list[TreatmentPlanItemResponse])
async def list_my_active_plan_items(
    only_schedulable: bool = Query(default=True),
    current_patient: User = Depends(get_current_patient),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> list[TreatmentPlanItemResponse]:
    return await service.list_my_active_plan_items(
        user_id=current_patient.id,
        only_schedulable=only_schedulable,
    )


@router.get("/me/{plan_id}", response_model=TreatmentPlanResponse)
async def get_my_treatment_plan(
    plan_id: int,
    current_patient: User = Depends(get_current_patient),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> TreatmentPlanResponse:
    return await service.get_patient_plan_by_user(plan_id, user_id=current_patient.id)


@router.post(
    "",
    response_model=TreatmentPlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_treatment_plan(
    payload: TreatmentPlanCreate,
    current_doctor: User = Depends(get_current_doctor),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> TreatmentPlanResponse:
    doctor = await service.doctor_repo.get_by_user_id(current_doctor.id)
    if doctor is None:
        raise ServiceError(status_code=404, detail="Doctor profile not found")
    return await service.create_treatment_plan(payload, doctor_id=doctor.id)


@router.get("", response_model=list[TreatmentPlanResponse])
async def list_treatment_plans(
    patient_id: int | None = Query(default=None, gt=0),
    status_filter: TreatmentPlanStatus | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    current_user: User = Depends(get_current_active_user),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> list[TreatmentPlanResponse]:
    if current_user.role not in {UserRole.DOCTOR, UserRole.ADMIN}:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return await service.list_plans_admin_or_doctor(
        patient_id=patient_id,
        status_filter=status_filter,
        offset=offset,
        limit=limit,
    )


@router.get("/{plan_id}", response_model=TreatmentPlanResponse)
async def get_treatment_plan(
    plan_id: int,
    current_user: User = Depends(get_current_active_user),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> TreatmentPlanResponse:
    if current_user.role not in {UserRole.DOCTOR, UserRole.ADMIN}:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return await service.get_plan(plan_id)


@router.patch("/{plan_id}/status", response_model=TreatmentPlanResponse)
async def update_treatment_plan_status(
    plan_id: int,
    payload: TreatmentPlanStatusUpdate,
    current_user: User = Depends(get_current_active_user),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> TreatmentPlanResponse:
    if current_user.role not in {UserRole.DOCTOR, UserRole.ADMIN}:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return await service.update_plan_status(plan_id, payload)


@router.post(
    "/{plan_id}/items",
    response_model=TreatmentPlanItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_treatment_plan_item(
    plan_id: int,
    payload: TreatmentPlanItemCreate,
    current_user: User = Depends(get_current_active_user),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> TreatmentPlanItemResponse:
    if current_user.role not in {UserRole.DOCTOR, UserRole.ADMIN}:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return await service.add_plan_item(plan_id, payload)


@router.patch("/items/{item_id}", response_model=TreatmentPlanItemResponse)
async def update_treatment_plan_item(
    item_id: int,
    payload: TreatmentPlanItemUpdate,
    current_user: User = Depends(get_current_active_user),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> TreatmentPlanItemResponse:
    if current_user.role not in {UserRole.DOCTOR, UserRole.ADMIN}:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return await service.update_plan_item(item_id, payload)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_treatment_plan_item(
    item_id: int,
    _current_doctor: User = Depends(get_current_doctor),
    service: TreatmentPlanService = Depends(get_treatment_plan_service),
) -> None:
    await service.delete_plan_item(item_id)