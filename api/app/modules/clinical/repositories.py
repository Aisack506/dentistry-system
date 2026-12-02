from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.clinical.models import ClinicalNote, OdontogramEntry, Prescription


class ClinicalRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    # ODONTOGRAM ENTRIES
    async def get_odontogram_entry_by_id(self, entry_id: int) -> OdontogramEntry | None:
        stmt = select(OdontogramEntry).where(OdontogramEntry.id == entry_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_odontogram_entries(
        self,
        *,
        patient_id: int | None = None,
        appointment_id: int | None = None,
        doctor_id: int | None = None,
        tooth_fdi: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[OdontogramEntry]:
        stmt = select(OdontogramEntry)
        if patient_id is not None:
            stmt = stmt.where(OdontogramEntry.patient_id == patient_id)
        if appointment_id is not None:
            stmt = stmt.where(OdontogramEntry.appointment_id == appointment_id)
        if doctor_id is not None:
            stmt = stmt.where(OdontogramEntry.doctor_id == doctor_id)
        if tooth_fdi is not None:
            stmt = stmt.where(OdontogramEntry.tooth_fdi == tooth_fdi)
        stmt = (
            stmt.order_by(OdontogramEntry.recorded_at.desc(), OdontogramEntry.id.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_odontogram_entry(self, data: dict) -> OdontogramEntry:
        entry = OdontogramEntry(**data)
        self.db.add(entry)
        await self.db.flush()
        return entry

    async def update_odontogram_entry(
        self,
        entry_id: int,
        data: dict,
    ) -> OdontogramEntry | None:
        if not data:
            return await self.get_odontogram_entry_by_id(entry_id)

        stmt = (
            update(OdontogramEntry)
            .where(OdontogramEntry.id == entry_id)
            .values(**data)
        )
        result = await self.db.execute(stmt)
        if (result.rowcount or 0) == 0:
            return None

        await self.db.flush()
        return await self.get_odontogram_entry_by_id(entry_id)

    async def delete_odontogram_entry(self, entry_id: int) -> bool:
        stmt = delete(OdontogramEntry).where(OdontogramEntry.id == entry_id)
        result = await self.db.execute(stmt)
        await self.db.flush()
        return (result.rowcount or 0) > 0

    # CLINICAL NOTES
    async def get_clinical_note_by_id(self, note_id: int) -> ClinicalNote | None:
        stmt = select(ClinicalNote).where(ClinicalNote.id == note_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_clinical_note_by_appointment_id(self, appointment_id: int) -> ClinicalNote | None:
        stmt = select(ClinicalNote).where(ClinicalNote.appointment_id == appointment_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_clinical_notes(
        self,
        *,
        patient_id: int | None = None,
        doctor_id: int | None = None,
        appointment_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[ClinicalNote]:
        stmt = select(ClinicalNote)
        if patient_id is not None:
            stmt = stmt.where(ClinicalNote.patient_id == patient_id)
        if doctor_id is not None:
            stmt = stmt.where(ClinicalNote.doctor_id == doctor_id)
        if appointment_id is not None:
            stmt = stmt.where(ClinicalNote.appointment_id == appointment_id)
        stmt = (
            stmt.order_by(ClinicalNote.created_at.desc(), ClinicalNote.id.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_clinical_note(self, data: dict) -> ClinicalNote:
        note = ClinicalNote(**data)
        self.db.add(note)
        await self.db.flush()
        return note

    async def update_clinical_note(
        self,
        note_id: int,
        data: dict,
    ) -> ClinicalNote | None:
        if not data:
            return await self.get_clinical_note_by_id(note_id)

        stmt = (
            update(ClinicalNote)
            .where(ClinicalNote.id == note_id)
            .values(**data)
        )
        result = await self.db.execute(stmt)
        if (result.rowcount or 0) == 0:
            return None

        await self.db.flush()
        return await self.get_clinical_note_by_id(note_id)

    async def delete_clinical_note(self, note_id: int) -> bool:
        stmt = delete(ClinicalNote).where(ClinicalNote.id == note_id)
        result = await self.db.execute(stmt)
        await self.db.flush()
        return (result.rowcount or 0) > 0

    # PRESCRIPTIONS
    async def get_prescription_by_id(self, prescription_id: int) -> Prescription | None:
        stmt = select(Prescription).where(Prescription.id == prescription_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_prescriptions(
        self,
        *,
        patient_id: int | None = None,
        doctor_id: int | None = None,
        appointment_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Prescription]:
        stmt = select(Prescription)
        if patient_id is not None:
            stmt = stmt.where(Prescription.patient_id == patient_id)
        if doctor_id is not None:
            stmt = stmt.where(Prescription.doctor_id == doctor_id)
        if appointment_id is not None:
            stmt = stmt.where(Prescription.appointment_id == appointment_id)
        stmt = (
            stmt.order_by(Prescription.issued_at.desc(), Prescription.id.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_prescription(self, data: dict) -> Prescription:
        prescription = Prescription(**data)
        self.db.add(prescription)
        await self.db.flush()
        return prescription

    async def update_prescription(
        self,
        prescription_id: int,
        data: dict,
    ) -> Prescription | None:
        if not data:
            return await self.get_prescription_by_id(prescription_id)

        stmt = (
            update(Prescription)
            .where(Prescription.id == prescription_id)
            .values(**data)
        )
        result = await self.db.execute(stmt)
        if (result.rowcount or 0) == 0:
            return None

        await self.db.flush()
        return await self.get_prescription_by_id(prescription_id)

    async def delete_prescription(self, prescription_id: int) -> bool:
        stmt = delete(Prescription).where(Prescription.id == prescription_id)
        result = await self.db.execute(stmt)
        await self.db.flush()
        return (result.rowcount or 0) > 0