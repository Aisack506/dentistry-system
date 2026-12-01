from typing import Annotated
from fastapi import APIRouter, Depends, Query, status
from app.core.dependencies import (
    get_patient_service,
    require_roles, get_current_patient,
)
from app.modules.auth.models import User
from app.modules.patients.schemas import PatientCreate, PatientResponse, PatientUpdate
from app.modules.patients.services import PatientService
from app.shared.enums import UserRole


router = APIRouter(
    prefix="/patients",
    tags=["patients"],
)


@router.get(
    "/me",
    response_model=PatientResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current patient profile",
)
async def get_my_patient_profile(
    current_user: Annotated[User, Depends(get_current_patient)],
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientResponse:
    patient = await service.get_patient_by_user_id(user_id=current_user.id)
    return PatientResponse.model_validate(patient)


@router.patch(
    "/me",
    response_model=PatientResponse,
    status_code=status.HTTP_200_OK,
    summary="Update current patient profile",
)
async def update_my_patient_profile(
    payload: PatientUpdate,
    current_user: Annotated[User, Depends(get_current_patient)],
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientResponse:
    updated = await service.update_patient_by_user_id(
        user_id=current_user.id,
        payload=payload,
    )
    return PatientResponse.model_validate(updated)



@router.post(
    "",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a patient profile",
)
async def create_patient(
    payload: PatientCreate,
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientResponse:
    patient = await service.create_patient_profile(payload=payload, commit=True)
    return PatientResponse.model_validate(patient)


@router.get(
    "",
    response_model=list[PatientResponse],
    status_code=status.HTTP_200_OK,
    summary="List patients",
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)
async def list_patients(
    service: Annotated[PatientService, Depends(get_patient_service)],
    skip: int = Query(default=0, ge=0, description="Number of records to skip."),
    limit: int = Query(default=100, ge=1, le=200, description="Maximum number of records to return."),
) -> list[PatientResponse]:
    patients = await service.list_patients(skip=skip, limit=limit)
    return [PatientResponse.model_validate(patient) for patient in patients]


@router.get(
    "/{patient_id}",
    response_model=PatientResponse,
    status_code=status.HTTP_200_OK,
    summary="Get patient by ID",
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)
async def get_patient(
    patient_id: int,
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientResponse:
    patient = await service.get_patient(patient_id=patient_id)
    return PatientResponse.model_validate(patient)


@router.patch(
    "/{patient_id}",
    response_model=PatientResponse,
    status_code=status.HTTP_200_OK,
    summary="Update patient by ID",
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)
async def update_patient(
    patient_id: int,
    payload: PatientUpdate,
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientResponse:
    patient = await service.update_patient(patient_id=patient_id, payload=payload)
    return PatientResponse.model_validate(patient)