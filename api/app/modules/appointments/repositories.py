from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.appointments.models import Appointment, AppointmentReminder
from app.modules.patients.models import Patient
from app.shared.enums import AppointmentStatus


class AppointmentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(
        self,
        appointment_id: int,
        *,
        for_update: bool = False,
    ) -> Appointment | None:
        stmt = (
            select(Appointment)
            .options(selectinload(Appointment.reminders))
            .where(Appointment.id == appointment_id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_appointments(
        self,
        *,
        patient_id: int | None = None,
        doctor_id: int | None = None,
        status: AppointmentStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[Appointment]:
        stmt = (
            select(Appointment)
            .options(selectinload(Appointment.reminders))
            .order_by(Appointment.created_at.desc(), Appointment.id.desc())
            .offset(offset)
            .limit(limit)
        )
        if patient_id is not None:
            stmt = stmt.where(Appointment.patient_id == patient_id)
        if doctor_id is not None:
            stmt = stmt.where(Appointment.doctor_id == doctor_id)
        if status is not None:
            stmt = stmt.where(Appointment.status == status)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create_appointment(self, data: dict[str, Any]) -> Appointment:
        appointment = Appointment(**data)
        self.db.add(appointment)
        await self.db.flush()
        refreshed = await self.get_by_id(appointment.id)
        assert refreshed is not None
        return refreshed

    async def update_appointment(
        self,
        appointment: Appointment,
        data: dict[str, Any],
    ) -> Appointment:
        for key, value in data.items():
            setattr(appointment, key, value)
        await self.db.flush()
        refreshed = await self.get_by_id(appointment.id)
        assert refreshed is not None
        return refreshed

    async def create_reminder(self, data: dict[str, Any]) -> AppointmentReminder:
        reminder = AppointmentReminder(**data)
        self.db.add(reminder)
        await self.db.flush()
        return reminder

    async def list_confirmed_in_reminder_window(
            self,
            *,
            window_start: datetime,
            window_end: datetime,
    ) -> list[Appointment]:
        stmt = (
            select(Appointment)
            .options(selectinload(Appointment.reminders))
            .where(
                Appointment.status == AppointmentStatus.CONFIRMED,
                Appointment.scheduled_start_at.is_not(None),
                Appointment.scheduled_start_at >= window_start,
                Appointment.scheduled_start_at < window_end,
            )
            .order_by(Appointment.scheduled_start_at.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_patients_by_ids(self, patient_ids: list[int]) -> dict[int, Patient]:
        if not patient_ids:
            return {}
        stmt = select(Patient).where(Patient.id.in_(patient_ids))
        result = await self.db.execute(stmt)
        patients = result.scalars().all()
        return {patient.id: patient for patient in patients}

    from app.modules.appointments.models import AppointmentReminder

    async def update_reminder(
            self,
            reminder: AppointmentReminder,
            fields: dict,
    ) -> AppointmentReminder:
        for key, value in fields.items():
            setattr(reminder, key, value)
        await self.db.flush()
        return reminder