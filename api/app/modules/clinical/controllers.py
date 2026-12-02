from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import (
    ClinicalActor,
    get_clinical_actor,
    get_clinical_service,
)
from app.modules.clinical.schemas import (
    ClinicalNoteCreate,
    ClinicalNoteResponse,
    ClinicalNoteUpdate,
    OdontogramEntryCreate,
    OdontogramEntryResponse,
    OdontogramEntryUpdate,
    PrescriptionCreate,
    PrescriptionResponse,
    PrescriptionUpdate,
)
from app.modules.clinical.services import ClinicalService

router = APIRouter(prefix="/clinicals", tags=["Clinicals"])


# ODONTOGRAM ENTRIES
@router.get("/odontogram", response_model=list[OdontogramEntryResponse])
async def list_odontogram_entries(
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
    patient_id: int | None = Query(default=None, gt=0),
    appointment_id: int | None = Query(default=None, gt=0),
    doctor_id: int | None = Query(default=None, gt=0),
    tooth_fdi: str | None = Query(default=None, min_length=2, max_length=2),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
):
    scoped_doctor_id = ClinicalService._resolve_list_doctor_id(actor, doctor_id)
    return await clinical_service.list_odontogram_entries(
        patient_id=patient_id,
        appointment_id=appointment_id,
        doctor_id=scoped_doctor_id,
        tooth_fdi=tooth_fdi,
        skip=skip,
        limit=limit,
    )


@router.get("/odontogram/{entry_id}", response_model=OdontogramEntryResponse)
async def get_odontogram_entry_by_id(
    entry_id: int,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    entry = await clinical_service.get_odontogram_entry(entry_id)
    ClinicalService._validate_record_access(actor, entry.doctor_id)
    return entry


@router.post(
    "/odontogram",
    response_model=OdontogramEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_odontogram_entry(
    payload: OdontogramEntryCreate,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    ClinicalService._validate_create_doctor_id(actor, payload.doctor_id)
    return await clinical_service.create_odontogram_entry(payload, commit=True)


@router.patch("/odontogram/{entry_id}", response_model=OdontogramEntryResponse)
async def update_odontogram_entry(
    entry_id: int,
    payload: OdontogramEntryUpdate,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    entry = await clinical_service.get_odontogram_entry(entry_id)
    ClinicalService._validate_record_access(actor, entry.doctor_id)
    return await clinical_service.update_odontogram_entry(entry_id, payload, commit=True)


@router.delete("/odontogram/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_odontogram_entry(
    entry_id: int,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    entry = await clinical_service.get_odontogram_entry(entry_id)
    ClinicalService._validate_record_access(actor, entry.doctor_id)
    await clinical_service.delete_odontogram_entry(entry_id, commit=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# CLINICAL NOTES
@router.get("/notes", response_model=list[ClinicalNoteResponse])
async def list_clinical_notes(
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
    patient_id: int | None = Query(default=None, gt=0),
    doctor_id: int | None = Query(default=None, gt=0),
    appointment_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
):
    scoped_doctor_id = ClinicalService._resolve_list_doctor_id(actor, doctor_id)
    return await clinical_service.list_clinical_notes(
        patient_id=patient_id,
        doctor_id=scoped_doctor_id,
        appointment_id=appointment_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/notes/by-appointment/{appointment_id}",
    response_model=ClinicalNoteResponse,
)
async def get_clinical_note_by_appointment(
    appointment_id: int,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    note = await clinical_service.get_clinical_note_by_appointment(appointment_id)
    ClinicalService._validate_record_access(actor, note.doctor_id)
    return note


@router.get("/notes/{note_id}", response_model=ClinicalNoteResponse)
async def get_clinical_note_by_id(
    note_id: int,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    note = await clinical_service.get_clinical_note(note_id)
    ClinicalService._validate_record_access(actor, note.doctor_id)
    return note


@router.post(
    "/notes",
    response_model=ClinicalNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_clinical_note(
    payload: ClinicalNoteCreate,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    ClinicalService._validate_create_doctor_id(actor, payload.doctor_id)
    return await clinical_service.create_clinical_note(payload, commit=True)


@router.patch("/notes/{note_id}", response_model=ClinicalNoteResponse)
async def update_clinical_note(
    note_id: int,
    payload: ClinicalNoteUpdate,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    note = await clinical_service.get_clinical_note(note_id)
    ClinicalService._validate_record_access(actor, note.doctor_id)
    return await clinical_service.update_clinical_note(note_id, payload, commit=True)


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_clinical_note(
    note_id: int,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    note = await clinical_service.get_clinical_note(note_id)
    ClinicalService._validate_record_access(actor, note.doctor_id)
    await clinical_service.delete_clinical_note(note_id, commit=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# PRESCRIPTIONS
@router.get("/prescriptions", response_model=list[PrescriptionResponse])
async def list_prescriptions(
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
    patient_id: int | None = Query(default=None, gt=0),
    doctor_id: int | None = Query(default=None, gt=0),
    appointment_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
):
    scoped_doctor_id = ClinicalService._resolve_list_doctor_id(actor, doctor_id)
    return await clinical_service.list_prescriptions(
        patient_id=patient_id,
        doctor_id=scoped_doctor_id,
        appointment_id=appointment_id,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/prescriptions/{prescription_id}",
    response_model=PrescriptionResponse,
)
async def get_prescription_by_id(
    prescription_id: int,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    prescription = await clinical_service.get_prescription(prescription_id)
    ClinicalService._validate_record_access(actor, prescription.doctor_id)
    return prescription


@router.post(
    "/prescriptions",
    response_model=PrescriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_prescription(
    payload: PrescriptionCreate,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    ClinicalService._validate_create_doctor_id(actor, payload.doctor_id)
    return await clinical_service.create_prescription(payload, commit=True)


@router.patch(
    "/prescriptions/{prescription_id}",
    response_model=PrescriptionResponse,
)
async def update_prescription(
    prescription_id: int,
    payload: PrescriptionUpdate,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    prescription = await clinical_service.get_prescription(prescription_id)
    ClinicalService._validate_record_access(actor, prescription.doctor_id)
    return await clinical_service.update_prescription(prescription_id, payload, commit=True)


@router.delete("/prescriptions/{prescription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_prescription(
    prescription_id: int,
    clinical_service: Annotated[ClinicalService, Depends(get_clinical_service)],
    actor: Annotated[ClinicalActor, Depends(get_clinical_actor)],
):
    prescription = await clinical_service.get_prescription(prescription_id)
    ClinicalService._validate_record_access(actor, prescription.doctor_id)
    await clinical_service.delete_prescription(prescription_id, commit=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)