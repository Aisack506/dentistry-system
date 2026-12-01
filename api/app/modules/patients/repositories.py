from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.patients.models import Patient


class PatientRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, patient_id: int, include_user: bool = True) -> Patient | None:
        stmt = select(Patient).where(Patient.id == patient_id)
        if include_user:
            stmt = stmt.options(selectinload(Patient.user))
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_by_user_id(self, user_id: int, include_user: bool = True) -> Patient | None:
        stmt = select(Patient).where(Patient.user_id == user_id)
        if include_user:
            stmt = stmt.options(selectinload(Patient.user))
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_all(
        self,
        offset: int = 0,
        limit: int = 100,
        include_user: bool = True,
    ) -> list[Patient]:
        stmt = select(Patient).offset(offset).limit(limit)
        if include_user:
            stmt = stmt.options(selectinload(Patient.user))
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create(self, data: dict) -> Patient:
        patient = Patient(**data)
        self.db.add(patient)
        await self.db.flush()
        await self.db.refresh(patient)
        return patient

    async def update(self, patient_id: int, data: dict) -> Patient | None:
        if not data:
            return await self.get_by_id(patient_id, include_user=True)

        stmt = update(Patient).where(Patient.id == patient_id).values(**data)
        result = await self.db.execute(stmt)
        if result.rowcount == 0: return None

        await self.db.flush()
        return await self.get_by_id(patient_id, include_user=True)

    async def update_by_user_id(self, user_id: int, data: dict) -> Patient | None:
        if not data:
            return await self.get_by_user_id(user_id, include_user=True)

        stmt = update(Patient).where(Patient.user_id == user_id).values(**data)
        result = await self.db.execute(stmt)
        if result.rowcount == 0: return None

        await self.db.flush()
        return await self.get_by_user_id(user_id, include_user=True)

    async def increment_attendance_counter(self, patient_id: int, attended: bool) -> Patient | None:
        column = Patient.attended_count if attended else Patient.no_show_count
        stmt = (
            update(Patient)
            .where(Patient.id == patient_id)
            .values({column.key: column + 1})
        )
        result = await self.db.execute(stmt)
        if result.rowcount == 0:
            return None
        await self.db.flush()
        return await self.get_by_id(patient_id, include_user=True)