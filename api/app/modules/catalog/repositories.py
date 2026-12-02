from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.catalog.models import Procedure, Specialty


class CatalogRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_specialty_by_id(
        self,
        specialty_id: int,
        *,
        include_procedures: bool = False,
    ) -> Specialty | None:
        stmt = select(Specialty).where(Specialty.id == specialty_id)
        if include_procedures:
            stmt = stmt.options(selectinload(Specialty.procedures))
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_specialty_by_name(self, name: str) -> Specialty | None:
        stmt = select(Specialty).where(func.lower(Specialty.name) == name.strip().lower())
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_specialties(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        include_procedures: bool = False,
    ) -> list[Specialty]:
        stmt = select(Specialty)
        if include_procedures:
            stmt = stmt.options(selectinload(Specialty.procedures))
        stmt = stmt.order_by(Specialty.id).offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_specialty(self, data: dict) -> Specialty:
        specialty = Specialty(**data)
        self.db.add(specialty)
        await self.db.flush()
        return specialty

    async def update_specialty(
        self,
        specialty_id: int,
        data: dict,
    ) -> Specialty | None:
        if not data:
            return await self.get_specialty_by_id(specialty_id)

        stmt = (
            update(Specialty)
            .where(Specialty.id == specialty_id)
            .values(**data)
        )
        result = await self.db.execute(stmt)
        if (result.rowcount or 0) == 0:
            return None

        await self.db.flush()
        return await self.get_specialty_by_id(specialty_id)

    async def count_procedures_by_specialty(self, specialty_id: int) -> int:
        stmt = select(func.count(Procedure.id)).where(Procedure.specialty_id == specialty_id)
        result = await self.db.execute(stmt)
        return int(result.scalar_one() or 0)

    async def delete_specialty(self, specialty_id: int) -> bool:
        stmt = delete(Specialty).where(Specialty.id == specialty_id)
        result = await self.db.execute(stmt)
        await self.db.flush()
        return (result.rowcount or 0) > 0

    # PROCEDURES
    async def get_procedure_by_id(
        self,
        procedure_id: int,
        *,
        include_specialty: bool = True,
    ) -> Procedure | None:
        stmt = select(Procedure).where(Procedure.id == procedure_id)
        if include_specialty:
            stmt = stmt.options(selectinload(Procedure.specialty))
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_procedures(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        specialty_id: int | None = None,
        only_active: bool = False,
        include_specialty: bool = True,
    ) -> list[Procedure]:
        stmt = select(Procedure)
        if include_specialty:
            stmt = stmt.options(selectinload(Procedure.specialty))
        if specialty_id is not None:
            stmt = stmt.where(Procedure.specialty_id == specialty_id)
        if only_active:
            stmt = stmt.where(Procedure.is_active.is_(True))
        stmt = stmt.order_by(Procedure.id).offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_procedure(self, data: dict) -> Procedure:
        procedure = Procedure(**data)
        self.db.add(procedure)
        await self.db.flush()
        return procedure

    async def update_procedure(
        self,
        procedure_id: int,
        data: dict,
    ) -> Procedure | None:
        if not data:
            return await self.get_procedure_by_id(procedure_id)

        stmt = (
            update(Procedure)
            .where(Procedure.id == procedure_id)
            .values(**data)
        )
        result = await self.db.execute(stmt)
        if (result.rowcount or 0) == 0:
            return None

        await self.db.flush()
        return await self.get_procedure_by_id(procedure_id)

    async def delete_procedure(self, procedure_id: int) -> bool:
        stmt = delete(Procedure).where(Procedure.id == procedure_id)
        result = await self.db.execute(stmt)
        await self.db.flush()
        return (result.rowcount or 0) > 0