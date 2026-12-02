import logging
from datetime import date, datetime, time, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ServiceError
from app.modules.doctors.models import Doctor, DoctorSchedule, ScheduleException
from app.modules.doctors.repositories import DoctorRepository
from app.modules.doctors.schemas import (
    DailyAvailability,
    DoctorAvailabilityResponse,
    DoctorCreate,
    DoctorProfileUpdate,
    DoctorScheduleItem,
    DoctorUpdate,
    ScheduleExceptionCreate,
    TimeSlot,
)
from app.modules.users.repositories import UserRepository
from app.shared.enums import UserRole

logger = logging.getLogger(__name__)


class DoctorService:
    def __init__(
        self,
        db: AsyncSession,
        doctor_repo: DoctorRepository,
        user_repo: UserRepository | None = None,
    ):
        self.db = db
        self.doctor_repo = doctor_repo
        self.user_repo = user_repo

    @staticmethod
    def _validate_schedule_collection(schedules: list[dict]) -> None:
        by_day: dict[int, list[tuple[time, time]]] = {}
        for item in schedules:
            day = item.get("day_of_week")
            start = item.get("start_time")
            end = item.get("end_time")

            if day is None or not (0 <= day <= 6):
                raise ServiceError(status_code=422, detail="day_of_week must be between 0 and 6")
            if start is None or end is None or end <= start:
                raise ServiceError(status_code=422, detail="end_time must be greater than start_time")

            by_day.setdefault(day, []).append((start, end))

        for day, intervals in by_day.items():
            ordered = sorted(intervals, key=lambda pair: pair[0])
            for idx in range(1, len(ordered)):
                _prev_start, prev_end = ordered[idx - 1]
                curr_start, _curr_end = ordered[idx]
                if curr_start < prev_end:
                    raise ServiceError(
                        status_code=409,
                        detail=f"Schedule overlaps with an existing block on day_of_week={day}",
                    )

    @staticmethod
    def _merge_windows(windows: list[tuple[time, time]]) -> list[tuple[time, time]]:
        if not windows:
            return []
        ordered = sorted(windows, key=lambda pair: (pair[0], pair[1]))
        merged = [ordered[0]]
        for start, end in ordered[1:]:
            prev_start, prev_end = merged[-1]
            if start <= prev_end:
                merged[-1] = (prev_start, max(prev_end, end))
            else:
                merged.append((start, end))
        return merged

    @staticmethod
    def _subtract_block(
        windows: list[tuple[time, time]],
        block_start: time,
        block_end: time,
    ) -> list[tuple[time, time]]:
        if block_end <= block_start:
            return windows
        result: list[tuple[time, time]] = []
        for start, end in windows:
            if block_end <= start or block_start >= end:
                result.append((start, end))
            else:
                if block_start > start:
                    result.append((start, block_start))
                if block_end < end:
                    result.append((block_end, end))
        return result

    @staticmethod
    def _build_slots(
        windows: list[tuple[time, time]],
        duration_minutes: int,
        step_minutes: int = 15,
    ) -> list[TimeSlot]:
        ref_date = date(2000, 1, 1)
        duration = timedelta(minutes=duration_minutes)
        step = timedelta(minutes=step_minutes)
        slots: list[TimeSlot] = []

        for start, end in windows:
            window_start = datetime.combine(ref_date, start)
            window_end = datetime.combine(ref_date, end)
            cursor = window_start

            while cursor + duration <= window_end:
                slots.append(
                    TimeSlot(
                        start_time=cursor.time(),
                        end_time=(cursor + duration).time(),
                    )
                )
                cursor += step

        return slots

    async def create_doctor_profile(
        self,
        payload: DoctorCreate,
        *,
        commit: bool = True,
    ) -> Doctor:
        try:
            existing_by_user = await self.doctor_repo.get_by_user_id(
                payload.user_id,
                include_relations=False,
            )
            if existing_by_user is not None:
                raise ServiceError(status_code=409, detail="Doctor profile already exists for this user")

            if self.user_repo is not None:
                user = await self.user_repo.get_user_by_id(payload.user_id)
                if user is None:
                    raise ServiceError(status_code=404, detail="User not found")
                if user.role != UserRole.DOCTOR:
                    await self.user_repo.update_user(payload.user_id, {"role": UserRole.DOCTOR})

            schedules_list = [s.model_dump() for s in payload.schedules]
            self._validate_schedule_collection(schedules_list)

            doctor_data = {
                "user_id": payload.user_id,
                "bio": payload.bio,
                "is_active": payload.is_active,
            }
            doctor = await self.doctor_repo.create(doctor_data)

            if payload.specialty_ids:
                await self.doctor_repo.replace_specialties(doctor.id, payload.specialty_ids)

            if schedules_list:
                await self.doctor_repo.replace_schedules(doctor.id, schedules_list)

            if commit:
                await self.db.commit()
                hydrated = await self.doctor_repo.get_by_id(doctor.id, include_relations=True)
                logger.info("Doctor profile created doctor_id=%s user_id=%s", doctor.id, payload.user_id)
                return hydrated  # type: ignore[return-value]

            await self.db.flush()
            logger.info("Doctor profile staged doctor_id=%s user_id=%s", doctor.id, payload.user_id)
            return doctor
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating doctor profile user_id=%s: %s", payload.user_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict creating doctor profile (duplicate or invalid reference)",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating doctor profile user_id=%s", payload.user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def get_doctor(self, doctor_id: int) -> Doctor:
        doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=True)
        if not doctor:
            raise ServiceError(status_code=404, detail="Doctor not found")
        return doctor

    async def get_doctor_by_user_id(self, user_id: int) -> Doctor:
        doctor = await self.doctor_repo.get_by_user_id(user_id, include_relations=True)
        if not doctor:
            raise ServiceError(status_code=404, detail="Doctor profile not found")
        return doctor

    async def list_doctors(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        only_active: bool = False,
        specialty_id: int | None = None,
    ) -> list[Doctor]:
        return await self.doctor_repo.list_all(
            offset=skip,
            limit=limit,
            only_active=only_active,
            specialty_id=specialty_id,
            include_relations=True,
        )

    async def update_doctor(self, doctor_id: int, payload: DoctorUpdate) -> Doctor:
        raw_data = payload.model_dump(exclude_unset=True)
        specialty_ids = raw_data.pop("specialty_ids", None)
        schedules_data = raw_data.pop("schedules", None)

        try:
            current = await self.doctor_repo.get_by_id(doctor_id, include_relations=True)
            if not current:
                raise ServiceError(status_code=404, detail="Doctor not found")

            if schedules_data is not None:
                self._validate_schedule_collection(schedules_data)

            if raw_data:
                updated = await self.doctor_repo.update(doctor_id, raw_data, include_relations=False)
                if not updated:
                    raise ServiceError(status_code=404, detail="Doctor not found")

            if specialty_ids is not None:
                await self.doctor_repo.replace_specialties(doctor_id, specialty_ids)

            if schedules_data is not None:
                await self.doctor_repo.replace_schedules(doctor_id, schedules_data)

            await self.db.commit()
            hydrated = await self.doctor_repo.get_by_id(doctor_id, include_relations=True)
            logger.info("Doctor updated doctor_id=%s", doctor_id)
            return hydrated  # type: ignore[return-value]
        except ServiceError:
            await self.db.rollback()
            raise
        except IntegrityError as exc:
            await self.db.rollback()
            logger.warning("Integrity error updating doctor doctor_id=%s: %s", doctor_id, exc)
            raise ServiceError(
                status_code=409,
                detail="Conflict updating doctor (invalid specialty or constraint)",
            ) from exc
        except Exception as exc:
            await self.db.rollback()
            logger.exception("Unexpected error updating doctor doctor_id=%s", doctor_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def update_my_profile(self, user_id: int, payload: DoctorProfileUpdate) -> Doctor:
        update_data = payload.model_dump(exclude_unset=True)
        try:
            if not update_data:
                doctor = await self.doctor_repo.get_by_user_id(user_id, include_relations=True)
                if not doctor:
                    raise ServiceError(status_code=404, detail="Doctor profile not found")
                return doctor

            updated = await self.doctor_repo.update_by_user_id(
                user_id,
                update_data,
                include_relations=True,
            )
            if not updated:
                raise ServiceError(status_code=404, detail="Doctor profile not found")

            await self.db.commit()
            logger.info("Doctor self-profile updated user_id=%s", user_id)
            return updated
        except ServiceError:
            await self.db.rollback()
            raise
        except Exception as exc:
            await self.db.rollback()
            logger.exception("Unexpected error updating doctor self-profile user_id=%s", user_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def get_schedules(self, doctor_id: int) -> list[DoctorSchedule]:
        doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=False)
        if not doctor:
            raise ServiceError(status_code=404, detail="Doctor not found")
        return await self.doctor_repo.get_schedules_by_doctor_id(doctor_id)

    async def add_schedule(
        self,
        doctor_id: int,
        payload: DoctorScheduleItem,
        *,
        commit: bool = True,
    ) -> DoctorSchedule:
        try:
            doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=False)
            if not doctor:
                raise ServiceError(status_code=404, detail="Doctor not found")

            existing = await self.doctor_repo.get_schedules_by_doctor_id(doctor_id)
            candidate_list = [
                {
                    "day_of_week": s.day_of_week,
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                }
                for s in existing
            ] + [payload.model_dump()]
            self._validate_schedule_collection(candidate_list)

            schedule = await self.doctor_repo.create_schedule(doctor_id, payload.model_dump())

            if commit:
                await self.db.commit()
                await self.db.refresh(schedule)
            else:
                await self.db.flush()

            return schedule
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Failed to add schedule for doctor_id=%s", doctor_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def replace_schedules(
        self,
        doctor_id: int,
        schedules: list[DoctorScheduleItem],
        *,
        commit: bool = True,
    ) -> list[DoctorSchedule]:
        try:
            doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=False)
            if not doctor:
                raise ServiceError(status_code=404, detail="Doctor not found")

            serialized = [item.model_dump() for item in schedules]
            self._validate_schedule_collection(serialized)

            created = await self.doctor_repo.replace_schedules(doctor_id, serialized)

            if commit:
                await self.db.commit()
                for item in created:
                    await self.db.refresh(item)
            else:
                await self.db.flush()

            return created
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Failed to replace schedules for doctor_id=%s", doctor_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def list_exceptions(
        self,
        doctor_id: int,
        start_date: date,
        end_date: date,
    ) -> list[ScheduleException]:
        if end_date < start_date:
            raise ServiceError(
                status_code=422,
                detail="end_date must be greater than or equal to start_date",
            )
        doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=False)
        if not doctor:
            raise ServiceError(status_code=404, detail="Doctor not found")
        return await self.doctor_repo.get_exceptions_for_range(doctor_id, start_date, end_date)

    async def create_exception(
        self,
        payload: ScheduleExceptionCreate,
        *,
        doctor_id: int | None = None,
        commit: bool = True,
    ) -> ScheduleException:
        try:
            if doctor_id is not None:
                doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=False)
                if not doctor:
                    raise ServiceError(status_code=404, detail="Doctor not found")

            if payload.end_time <= payload.start_time:
                raise ServiceError(
                    status_code=422,
                    detail="end_time must be greater than start_time",
                )

            exception = await self.doctor_repo.create_exception(doctor_id, payload.model_dump())

            if commit:
                await self.db.commit()
                await self.db.refresh(exception)
            else:
                await self.db.flush()

            return exception
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning("Integrity error creating exception doctor_id=%s: %s", doctor_id, exc)
            raise ServiceError(status_code=409, detail="Conflict creating schedule exception") from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Unexpected error creating exception doctor_id=%s", doctor_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc

    async def get_availability(
        self,
        doctor_id: int,
        start_date: date,
        end_date: date,
        duration_minutes: int,
        step_minutes: int = 15,
    ) -> DoctorAvailabilityResponse:
        if end_date < start_date:
            raise ServiceError(
                status_code=422,
                detail="end_date must be greater than or equal to start_date",
            )

        total_days = (end_date - start_date).days + 1
        if total_days > settings.MAX_AVAILABILITY_RANGE_DAYS:
            raise ServiceError(
                status_code=422,
                detail=f"Date range cannot exceed {settings.MAX_AVAILABILITY_RANGE_DAYS} days",
            )

        if duration_minutes <= 0:
            raise ServiceError(
                status_code=422,
                detail="duration_minutes must be greater than 0",
            )

        if step_minutes <= 0:
            raise ServiceError(
                status_code=422,
                detail="step_minutes must be greater than 0",
            )

        doctor = await self.doctor_repo.get_by_id(doctor_id, include_relations=True)
        if not doctor:
            raise ServiceError(status_code=404, detail="Doctor not found")

        if not doctor.is_active:
            return DoctorAvailabilityResponse(
                doctor_id=doctor_id,
                start_date=start_date,
                end_date=end_date,
                is_doctor_active=False,
                days=[],
            )

        schedules_by_weekday: dict[int, list[tuple[time, time]]] = {}
        for sched in doctor.schedules:
            schedules_by_weekday.setdefault(sched.day_of_week, []).append(
                (sched.start_time, sched.end_time)
            )

        exceptions = await self.doctor_repo.get_exceptions_for_range(
            doctor_id, start_date, end_date
        )
        exceptions_by_date: dict[date, list[ScheduleException]] = {}
        for exc in exceptions:
            exceptions_by_date.setdefault(exc.date, []).append(exc)

        days_result: list[DailyAvailability] = []
        current_date = start_date

        while current_date <= end_date:
            weekday = current_date.weekday()
            windows = self._merge_windows(schedules_by_weekday.get(weekday, []))

            for exc in exceptions_by_date.get(current_date, []):
                if exc.is_available:
                    windows = self._merge_windows(windows + [(exc.start_time, exc.end_time)])
                else:
                    windows = self._subtract_block(windows, exc.start_time, exc.end_time)

            slots = self._build_slots(windows, duration_minutes, step_minutes)

            days_result.append(
                DailyAvailability(
                    date=current_date,
                    day_of_week=weekday,
                    slots=slots,
                )
            )
            current_date += timedelta(days=1)

        return DoctorAvailabilityResponse(
            doctor_id=doctor_id,
            start_date=start_date,
            end_date=end_date,
            is_doctor_active=True,
            days=days_result,
        )

    async def delete_exception(
            self,
            exception_id: int,
            *,
            doctor_id: int | None = None,
            commit: bool = True,
    ) -> None:
        try:
            exception = await self.doctor_repo.get_exception_by_id(exception_id)
            if not exception:
                raise ServiceError(status_code=404, detail="Schedule exception not found")

            # Si se pasa doctor_id, evita borrar por error una excepción de otro doctor o global
            if doctor_id is not None and exception.doctor_id != doctor_id:
                raise ServiceError(
                    status_code=404,
                    detail="Schedule exception not found for this doctor",
                )

            deleted = await self.doctor_repo.delete_exception(exception_id)
            if not deleted:
                raise ServiceError(status_code=404, detail="Schedule exception not found")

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
            logger.exception("Failed to delete schedule exception_id=%s", exception_id)
            raise ServiceError(status_code=500, detail="Database transaction failed") from exc