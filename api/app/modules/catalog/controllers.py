from typing import Annotated
from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import (
    get_catalog_service,
    get_current_active_user,
    get_current_admin_user,
)
from app.modules.catalog.schemas import (
    ProcedureCreate,
    ProcedureResponse,
    ProcedureUpdate,
    SpecialtyCreate,
    SpecialtyResponse,
    SpecialtyUpdate,
)
from app.modules.catalog.services import CatalogService

router = APIRouter(prefix="/catalog", tags=["Catalog"])


# SPECIALTIES
@router.get(
    "/specialties",
    response_model=list[SpecialtyResponse],
    dependencies=[Depends(get_current_active_user)],
    summary="List specialties",
)
async def list_specialties(
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
):
    return await catalog_service.list_specialties(skip=skip, limit=limit)


@router.get(
    "/specialties/{specialty_id}",
    response_model=SpecialtyResponse,
    dependencies=[Depends(get_current_active_user)],
    summary="Get specialty by ID",
)
async def get_specialty_by_id(
    specialty_id: int,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    return await catalog_service.get_specialty(specialty_id)


@router.post(
    "/specialties",
    response_model=SpecialtyResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
    summary="Create a specialty (Admin)",
)
async def create_specialty(
    payload: SpecialtyCreate,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    return await catalog_service.create_specialty(payload, commit=True)


@router.patch(
    "/specialties/{specialty_id}",
    response_model=SpecialtyResponse,
    dependencies=[Depends(get_current_admin_user)],
    summary="Update a specialty (Admin)",
)
async def update_specialty(
    specialty_id: int,
    payload: SpecialtyUpdate,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    return await catalog_service.update_specialty(specialty_id, payload, commit=True)


@router.delete(
    "/specialties/{specialty_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin_user)],
    summary="Delete a specialty (Admin)",
)
async def delete_specialty(
    specialty_id: int,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    await catalog_service.delete_specialty(specialty_id, commit=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# PROCEDURES
@router.get(
    "/procedures",
    response_model=list[ProcedureResponse],
    dependencies=[Depends(get_current_active_user)],
    summary="List procedures",
)
async def list_procedures(
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    specialty_id: int | None = Query(default=None, gt=0),
    only_active: bool = Query(default=False),
):
    return await catalog_service.list_procedures(
        skip=skip,
        limit=limit,
        specialty_id=specialty_id,
        only_active=only_active,
    )


@router.get(
    "/procedures/{procedure_id}",
    response_model=ProcedureResponse,
    dependencies=[Depends(get_current_active_user)],
    summary="Get procedure by ID",
)
async def get_procedure_by_id(
    procedure_id: int,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    return await catalog_service.get_procedure(procedure_id, include_specialty=True)


@router.post(
    "/procedures",
    response_model=ProcedureResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(get_current_admin_user)],
    summary="Create a procedure (Admin)",
)
async def create_procedure(
    payload: ProcedureCreate,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    return await catalog_service.create_procedure(payload, commit=True)


@router.patch(
    "/procedures/{procedure_id}",
    response_model=ProcedureResponse,
    dependencies=[Depends(get_current_admin_user)],
    summary="Update a procedure (Admin)",
)
async def update_procedure(
    procedure_id: int,
    payload: ProcedureUpdate,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    return await catalog_service.update_procedure(procedure_id, payload, commit=True)


@router.delete(
    "/procedures/{procedure_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(get_current_admin_user)],
    summary="Delete a procedure (Admin)",
)
async def delete_procedure(
    procedure_id: int,
    catalog_service: Annotated[CatalogService, Depends(get_catalog_service)],
):
    await catalog_service.delete_procedure(procedure_id, commit=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)