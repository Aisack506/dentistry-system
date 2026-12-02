from datetime import date
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.doctors.models import (
    Doctor,
    DoctorSchedule,
    DoctorSpecialty,
    ScheduleException,
)


class DoctorRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _base_query(include_relations: bool = True):
        stmt = select(Doctor)
        if include_relations:
            stmt = stmt.options(
                selectinload(Doctor.user),
                selectinload(Doctor.specialties).selectinload(DoctorSpecialty.specialty),
                selectinload(Doctor.schedules),
            )
        return stmt

    async def get_by_id(self, doctor_id: int, include_relations: bool = True) -> Doctor | None:
        stmt = self._base_query(include_relations=include_relations).where(Doctor.id == doctor_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_by_user_id(self, user_id: int, include_relations: bool = True) -> Doctor | None:
        stmt = self._base_query(include_relations=include_relations).where(Doctor.user_id == user_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_all(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        only_active: bool = False,
        specialty_id: int | None = None,
        include_relations: bool = True,
    ) -> list[Doctor]:
        stmt = self._base_query(include_relations=include_relations)
        if only_active:
            stmt = stmt.where(Doctor.is_active.is_(True))
        if specialty_id is not None:
            stmt = stmt.join(Doctor.specialties).where(DoctorSpecialty.specialty_id == specialty_id)
        stmt = stmt.order_by(Doctor.id).offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        return list(result.scalars().unique().all())

    async def create(self, data: dict) -> Doctor:
        doctor = Doctor(**data)
        self.db.add(doctor)
        await self.db.flush()
        return doctor

    async def update(self, doctor_id: int, data: dict, include_relations: bool = True) -> Doctor | None:
        if not data:
            return await self.get_by_id(doctor_id, include_relations=include_relations)

        stmt = update(Doctor).where(Doctor.id == doctor_id).values(**data)
        result = await self.db.execute(stmt)
        if result.rowcount == 0:
            return None

        await self.db.flush()
        return await self.get_by_id(doctor_id, include_relations=include_relations)

    async def update_by_user_id(
        self,
        user_id: int,
        data: dict,
        include_relations: bool = True,
    ) -> Doctor | None:
        if not data:
            return await self.get_by_user_id(user_id, include_relations=include_relations)

        stmt = update(Doctor).where(Doctor.user_id == user_id).values(**data)
        result = await self.db.execute(stmt)
        if result.rowcount == 0:
            return None

        await self.db.flush()
        return await self.get_by_user_id(user_id, include_relations=include_relations)

    async def replace_specialties(self, doctor_id: int, specialty_ids: list[int]) -> None:
        await self.db.execute(
            delete(DoctorSpecialty).where(DoctorSpecialty.doctor_id == doctor_id)
        )
        unique_ids = list(dict.fromkeys(specialty_ids))
        for specialty_id in unique_ids:
            self.db.add(DoctorSpecialty(doctor_id=doctor_id, specialty_id=specialty_id))
        await self.db.flush()

    # SCHEDULES
    async def get_schedules_by_doctor_id(self, doctor_id: int) -> list[DoctorSchedule]:
        stmt = (
            select(DoctorSchedule)
            .where(DoctorSchedule.doctor_id == doctor_id)
            .order_by(DoctorSchedule.day_of_week, DoctorSchedule.start_time)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_schedule(self, doctor_id: int, data: dict) -> DoctorSchedule:
        schedule = DoctorSchedule(doctor_id=doctor_id, **data)
        self.db.add(schedule)
        await self.db.flush()
        return schedule

    async def replace_schedules(
        self,
        doctor_id: int,
        schedules_data: list[dict],
    ) -> list[DoctorSchedule]:
        await self.db.execute(
            delete(DoctorSchedule).where(DoctorSchedule.doctor_id == doctor_id)
        )
        created: list[DoctorSchedule] = []
        for item in schedules_data:
            schedule = DoctorSchedule(doctor_id=doctor_id, **item)
            self.db.add(schedule)
            created.append(schedule)
        await self.db.flush()
        return created

    # EXCEPTIONS
    async def create_exception(self, doctor_id: int | None, data: dict) -> ScheduleException:
        exception = ScheduleException(doctor_id=doctor_id, **data)
        self.db.add(exception)
        await self.db.flush()
        return exception

    async def get_exceptions_for_range(
        self,
        doctor_id: int,
        start_date: date,
        end_date: date,
    ) -> list[ScheduleException]:
        stmt = (
            select(ScheduleException)
            .where(
                ScheduleException.date >= start_date,
                ScheduleException.date <= end_date,
                (ScheduleException.doctor_id == doctor_id) | (ScheduleException.doctor_id.is_(None)),
            )
            .order_by(ScheduleException.date, ScheduleException.start_time)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_exception_by_id(self, exception_id: int) -> ScheduleException | None:
        stmt = select(ScheduleException).where(ScheduleException.id == exception_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def delete_exception(self, exception_id: int) -> bool:
        stmt = delete(ScheduleException).where(ScheduleException.id == exception_id)
        result = await self.db.execute(stmt)
        await self.db.flush()
        return (result.rowcount or 0) > 0