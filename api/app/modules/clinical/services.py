import logging
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ClinicalActor
from app.core.exceptions import ServiceError
from app.modules.clinical.models import ClinicalNote, OdontogramEntry, Prescription
from app.modules.clinical.repositories import ClinicalRepository
from app.modules.clinical.schemas import (
    ClinicalNoteCreate,
    ClinicalNoteUpdate,
    OdontogramEntryCreate,
    OdontogramEntryUpdate,
    PrescriptionCreate,
    PrescriptionUpdate,
)

logger = logging.getLogger(__name__)


class ClinicalService:
    def __init__(
        self,
        db: AsyncSession,
        clinical_repo: ClinicalRepository,
        doctor_repo: Any | None = None,
        patient_repo: Any | None = None,
        appointment_repo: Any | None = None,
    ):
        self.db = db
        self.clinical_repo = clinical_repo
        self.doctor_repo = doctor_repo
        self.patient_repo = patient_repo
        self.appointment_repo = appointment_repo

    @staticmethod
    def _clean_required_text(value: str, field_name: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ServiceError(status_code=422, detail=f"{field_name} cannot be empty")
        return cleaned

    @staticmethod
    def _clean_optional_text(value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @staticmethod
    def _resolve_list_doctor_id(
            actor: ClinicalActor,
            requested_doctor_id: int | None,
    ) -> int | None:
        if actor.is_admin:
            return requested_doctor_id
        if requested_doctor_id is not None and requested_doctor_id != actor.doctor_id:
            raise ServiceError(
                status_code=403,
                detail="Doctors can only list their own clinical records",
            )
        return actor.doctor_id

    @staticmethod
    def _validate_create_doctor_id(
            actor: ClinicalActor,
            payload_doctor_id: int,
    ) -> None:
        if actor.is_admin:
            return
        if actor.doctor_id != payload_doctor_id:
            raise ServiceError(
                status_code=403,
                detail="Doctors can only create clinical records under their own doctor_id",
            )

    @staticmethod
    def _validate_record_access(
            actor: ClinicalActor,
            record_doctor_id: int,
    ) -> None:
        if actor.is_admin:
            return
        if actor.doctor_id != record_doctor_id:
            raise ServiceError(
                status_code=403,
                detail="Not enough permissions to access or modify this clinical record",
            )

    async def _validate_doctor_if_available(self, doctor_id: int) -> None:
        if self.doctor_repo is None:
            return
        doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=False)
        if doctor is None:
            raise ServiceError(status_code=404, detail="Doctor not found")

    # ODONTOGRAM ENTRIES
    async def get_odontogram_entry(self, entry_id: int) -> OdontogramEntry:
        entry = await self.clinical_repo.get_odontogram_entry_by_id(entry_id)
        if not entry:
            raise ServiceError(status_code=404, detail="Odontogram entry not found")
        return entry

    async def list_odontogram_entries(
        self,
        *,
        patient_id: int | None = None,
        appointment_id: int | None = None,
        doctor_id: int | None = None,
        tooth_fdi: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[OdontogramEntry]:
        cleaned_tooth = tooth_fdi.strip() if tooth_fdi is not None else None
        return await self.clinical_repo.list_odontogram_entries(
            patient_id=patient_id,
            appointment_id=appointment_id,
            doctor_id=doctor_id,
            tooth_fdi=cleaned_tooth,
            offset=skip,
            limit=limit,
        )

    async def create_odontogram_entry(
        self,
        payload: OdontogramEntryCreate,
        *,
        commit: bool = True,
    ) -> OdontogramEntry:
        try:
            await self._validate_doctor_if_available(payload.doctor_id)

            condition_code = self._clean_required_text(payload.condition_code, "condition_code")
            notes = self._clean_optional_text(payload.notes)

            data = {
                "patient_id": payload.patient_id,
                "appointment_id": payload.appointment_id,
                "doctor_id": payload.doctor_id,
                "tooth_fdi": payload.tooth_fdi.strip(),
                "tooth_surface": payload.tooth_surface,
                "entry_type": payload.entry_type,
                "condition_code": condition_code,
                "notes": notes,
            }
            entry = await self.clinical_repo.create_odontogram_entry(data)

            if commit:
                await self.db.commit()
                await self.db.refresh(entry)
                logger.info("Odontogram entry created entry_id=%s", entry.id)
                return entry

            await self.db.flush()
            return entry
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating odontogram entry: %s", exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict creating odontogram entry (invalid patient, doctor, or appointment reference)",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating odontogram entry")
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_odontogram_entry(
        self,
        entry_id: int,
        payload: OdontogramEntryUpdate,
        *,
        commit: bool = True,
    ) -> OdontogramEntry:
        raw_data = payload.model_dump(exclude_unset=True)
        try:
            current = await self.clinical_repo.get_odontogram_entry_by_id(entry_id)
            if not current:
                raise ServiceError(status_code=404, detail="Odontogram entry not found")

            if "tooth_fdi" in raw_data and raw_data["tooth_fdi"] is not None:
                raw_data["tooth_fdi"] = raw_data["tooth_fdi"].strip()

            if "condition_code" in raw_data and raw_data["condition_code"] is not None:
                raw_data["condition_code"] = self._clean_required_text(
                    raw_data["condition_code"],
                    "condition_code",
                )

            if "notes" in raw_data:
                raw_data["notes"] = self._clean_optional_text(raw_data["notes"])

            updated = await self.clinical_repo.update_odontogram_entry(entry_id, raw_data)
            if not updated:
                raise ServiceError(status_code=404, detail="Odontogram entry not found")

            if commit:
                await self.db.commit()
                await self.db.refresh(updated)
                logger.info("Odontogram entry updated entry_id=%s", entry_id)
                return updated

            await self.db.flush()
            return updated
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error updating odontogram entry_id=%s: %s", entry_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict updating odontogram entry",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating odontogram entry_id=%s", entry_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def delete_odontogram_entry(
        self,
        entry_id: int,
        *,
        commit: bool = True,
    ) -> None:
        try:
            current = await self.clinical_repo.get_odontogram_entry_by_id(entry_id)
            if not current:
                raise ServiceError(status_code=404, detail="Odontogram entry not found")

            deleted = await self.clinical_repo.delete_odontogram_entry(entry_id)
            if not deleted:
                raise ServiceError(status_code=404, detail="Odontogram entry not found")

            if commit:
                await self.db.commit()
            else:
                await self.db.flush()
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Failed to delete odontogram entry_id=%s", entry_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    # CLINICAL NOTES
    async def get_clinical_note(self, note_id: int) -> ClinicalNote:
        note = await self.clinical_repo.get_clinical_note_by_id(note_id)
        if not note:
            raise ServiceError(status_code=404, detail="Clinical note not found")
        return note

    async def get_clinical_note_by_appointment(self, appointment_id: int) -> ClinicalNote:
        note = await self.clinical_repo.get_clinical_note_by_appointment_id(appointment_id)
        if not note:
            raise ServiceError(status_code=404, detail="Clinical note not found for this appointment")
        return note

    async def list_clinical_notes(
        self,
        *,
        patient_id: int | None = None,
        doctor_id: int | None = None,
        appointment_id: int | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[ClinicalNote]:
        return await self.clinical_repo.list_clinical_notes(
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_id=appointment_id,
            offset=skip,
            limit=limit,
        )

    async def create_clinical_note(
        self,
        payload: ClinicalNoteCreate,
        *,
        commit: bool = True,
    ) -> ClinicalNote:
        try:
            await self._validate_doctor_if_available(payload.doctor_id)

            existing = await self.clinical_repo.get_clinical_note_by_appointment_id(
                payload.appointment_id
            )
            if existing is not None:
                raise ServiceError(
                    status_code=409,
                    detail="A clinical note already exists for this appointment",
                )

            evolution_note = self._clean_required_text(payload.evolution_note, "evolution_note")

            data = {
                "appointment_id": payload.appointment_id,
                "patient_id": payload.patient_id,
                "doctor_id": payload.doctor_id,
                "evolution_note": evolution_note,
            }
            note = await self.clinical_repo.create_clinical_note(data)

            if commit:
                await self.db.commit()
                await self.db.refresh(note)
                logger.info("Clinical note created note_id=%s", note.id)
                return note

            await self.db.flush()
            return note
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating clinical note: %s", exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict creating clinical note (duplicate appointment note or invalid reference)",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating clinical note")
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_clinical_note(
        self,
        note_id: int,
        payload: ClinicalNoteUpdate,
        *,
        commit: bool = True,
    ) -> ClinicalNote:
        raw_data = payload.model_dump(exclude_unset=True)
        try:
            current = await self.clinical_repo.get_clinical_note_by_id(note_id)
            if not current:
                raise ServiceError(status_code=404, detail="Clinical note not found")

            if "evolution_note" in raw_data and raw_data["evolution_note"] is not None:
                raw_data["evolution_note"] = self._clean_required_text(
                    raw_data["evolution_note"],
                    "evolution_note",
                )

            updated = await self.clinical_repo.update_clinical_note(note_id, raw_data)
            if not updated:
                raise ServiceError(status_code=404, detail="Clinical note not found")

            if commit:
                await self.db.commit()
                await self.db.refresh(updated)
                logger.info("Clinical note updated note_id=%s", note_id)
                return updated

            await self.db.flush()
            return updated
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating clinical note_id=%s", note_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def delete_clinical_note(
        self,
        note_id: int,
        *,
        commit: bool = True,
    ) -> None:
        try:
            current = await self.clinical_repo.get_clinical_note_by_id(note_id)
            if not current:
                raise ServiceError(status_code=404, detail="Clinical note not found")

            deleted = await self.clinical_repo.delete_clinical_note(note_id)
            if not deleted:
                raise ServiceError(status_code=404, detail="Clinical note not found")

            if commit:
                await self.db.commit()
            else:
                await self.db.flush()
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Failed to delete clinical note_id=%s", note_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    # PRESCRIPTIONS
    async def get_prescription(self, prescription_id: int) -> Prescription:
        prescription = await self.clinical_repo.get_prescription_by_id(prescription_id)
        if not prescription:
            raise ServiceError(status_code=404, detail="Prescription not found")
        return prescription

    async def list_prescriptions(
        self,
        *,
        patient_id: int | None = None,
        doctor_id: int | None = None,
        appointment_id: int | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[Prescription]:
        return await self.clinical_repo.list_prescriptions(
            patient_id=patient_id,
            doctor_id=doctor_id,
            appointment_id=appointment_id,
            offset=skip,
            limit=limit,
        )

    async def create_prescription(
        self,
        payload: PrescriptionCreate,
        *,
        commit: bool = True,
    ) -> Prescription:
        try:
            await self._validate_doctor_if_available(payload.doctor_id)

            serialized_items = [
                {
                    **item.model_dump(),
                    "medication": self._clean_required_text(item.medication, "medication"),
                    "dosage": self._clean_required_text(item.dosage, "dosage"),
                    "frequency": self._clean_required_text(item.frequency, "frequency"),
                    "duration": self._clean_optional_text(item.duration),
                    "route": self._clean_optional_text(item.route) or "oral",
                    "instructions": self._clean_optional_text(item.instructions),
                }
                for item in payload.items
            ]

            data = {
                "appointment_id": payload.appointment_id,
                "patient_id": payload.patient_id,
                "doctor_id": payload.doctor_id,
                "items": serialized_items,
            }
            prescription = await self.clinical_repo.create_prescription(data)

            if commit:
                await self.db.commit()
                await self.db.refresh(prescription)
                logger.info("Prescription created prescription_id=%s", prescription.id)
                return prescription

            await self.db.flush()
            return prescription
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating prescription: %s", exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict creating prescription (invalid patient, doctor, or appointment reference)",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating prescription")
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_prescription(
        self,
        prescription_id: int,
        payload: PrescriptionUpdate,
        *,
        commit: bool = True,
    ) -> Prescription:
        raw_data = payload.model_dump(exclude_unset=True)
        try:
            current = await self.clinical_repo.get_prescription_by_id(prescription_id)
            if not current:
                raise ServiceError(status_code=404, detail="Prescription not found")

            if "items" in raw_data and raw_data["items"] is not None:
                serialized_items = []
                for item in payload.items:
                    serialized_items.append(
                        {
                            **item.model_dump(),
                            "medication": self._clean_required_text(item.medication, "medication"),
                            "dosage": self._clean_required_text(item.dosage, "dosage"),
                            "frequency": self._clean_required_text(item.frequency, "frequency"),
                            "duration": self._clean_optional_text(item.duration),
                            "route": self._clean_optional_text(item.route) or "oral",
                            "instructions": self._clean_optional_text(item.instructions),
                        }
                    )
                raw_data["items"] = serialized_items

            updated = await self.clinical_repo.update_prescription(prescription_id, raw_data)
            if not updated:
                raise ServiceError(status_code=404, detail="Prescription not found")

            if commit:
                await self.db.commit()
                await self.db.refresh(updated)
                logger.info("Prescription updated prescription_id=%s", prescription_id)
                return updated

            await self.db.flush()
            return updated
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error updating prescription_id=%s", prescription_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def delete_prescription(
        self,
        prescription_id: int,
        *,
        commit: bool = True,
    ) -> None:
        try:
            current = await self.clinical_repo.get_prescription_by_id(prescription_id)
            if not current:
                raise ServiceError(status_code=404, detail="Prescription not found")

            deleted = await self.clinical_repo.delete_prescription(prescription_id)
            if not deleted:
                raise ServiceError(status_code=404, detail="Prescription not found")

            if commit:
                await self.db.commit()
            else:
                await self.db.flush()
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Failed to delete prescription_id=%s", prescription_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc