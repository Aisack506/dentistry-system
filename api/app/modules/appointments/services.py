import logging
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ServiceError
from app.modules.appointments.mailer import send_email_reminder
from app.modules.appointments.models import Appointment
from app.modules.appointments.repositories import AppointmentRepository
from app.modules.appointments.schemas import (
    AppointmentRequestCreate,
    AppointmentResponse,
    AppointmentScheduleUpdate,
    AppointmentUpdate,
)
from app.modules.billing.services import BillingService
from app.modules.doctors.services import DoctorService
from app.shared.enums import AppointmentStatus, BillingSourceType, ReminderType, ReminderChannel, ReminderStatus

logger = logging.getLogger(__name__)

_CLINIC_TZ = ZoneInfo("America/Caracas")

_ALLOWED_STATUS_TRANSITIONS: dict[AppointmentStatus, set[AppointmentStatus]] = {
    AppointmentStatus.REQUESTED: {
        AppointmentStatus.REQUESTED,
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.CANCELLED,
    },
    AppointmentStatus.CONFIRMED: {
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.ATTENDED,
        AppointmentStatus.CANCELLED,
    },
    AppointmentStatus.ATTENDED: {
        AppointmentStatus.ATTENDED,
    },
    AppointmentStatus.CANCELLED: {
        AppointmentStatus.CANCELLED,
    },
}


class AppointmentService:
    def __init__(
        self,
        db: AsyncSession,
        appointment_repo: AppointmentRepository,
        doctor_service: DoctorService,
        billing_service: BillingService,
    ):
        self.db = db
        self.repo = appointment_repo
        self.doctor_service = doctor_service
        self.billing_service = billing_service

    async def _get_appointment_or_404(
        self,
        appointment_id: int,
        *,
        for_update: bool = False,
    ) -> Appointment:
        appointment = await self.repo.get_by_id(appointment_id, for_update=for_update)
        if appointment is None:
            raise ServiceError(status_code=404, detail="Appointment not found")
        return appointment

    async def _validate_doctor_assignment(
        self,
        doctor_id: int,
        appointment: Appointment,
    ) -> None:
        doctor = await self.doctor_service.get_doctor(doctor_id)
        if not doctor.is_active:
            raise ServiceError(status_code=409, detail="Assigned doctor is not active")

        if doctor.specialties:
            specialty_ids = {spec.id for spec in doctor.specialties}
            if appointment.specialty_id not in specialty_ids:
                raise ServiceError(
                    status_code=409,
                    detail="Doctor does not match the appointment specialty",
                )

    @staticmethod
    def _validate_status_transition(
        current_status: AppointmentStatus,
        next_status: AppointmentStatus,
    ) -> None:
        allowed = _ALLOWED_STATUS_TRANSITIONS.get(current_status, set())
        if next_status not in allowed:
            raise ServiceError(
                status_code=409,
                detail=(
                    f"Cannot transition appointment from "
                    f"{current_status.value} to {next_status.value}"
                ),
            )

    async def request_appointment(
        self,
        patient_id: int,
        payload: AppointmentRequestCreate,
        *,
        commit: bool = True,
    ) -> AppointmentResponse:
        """Creates a new appointment request in REQUESTED status if no duplicate exists."""
        try:
            existing_appointments = await self.repo.list_appointments(
                patient_id=patient_id,
                offset=0,
                limit=100,
            )

            active_statuses = {
                AppointmentStatus.REQUESTED,
                AppointmentStatus.CONFIRMED,
            }
            has_duplicate = any(
                appt.status in active_statuses
                and appt.specialty_id == payload.specialty_id
                and appt.procedure_id == payload.procedure_id
                and appt.treatment_plan_item_id == payload.treatment_plan_item_id
                for appt in existing_appointments
            )
            if has_duplicate:
                raise ServiceError(
                    status_code=409,
                    detail="Patient already has an active or requested appointment for this specialty/procedure",
                )

            appointment = await self.repo.create_appointment(
                {
                    "patient_id": patient_id,
                    "specialty_id": payload.specialty_id,
                    "procedure_id": payload.procedure_id,
                    "doctor_id": None,
                    "origin": payload.origin,
                    "requested_by_doctor_id": payload.requested_by_doctor_id,
                    "confirmed_by_admin_id": None,
                    "treatment_plan_item_id": payload.treatment_plan_item_id,
                    "status": AppointmentStatus.REQUESTED,
                    "scheduled_start_at": None,
                    "scheduled_end_at": None,
                    "patient_notes": payload.patient_notes,
                    "triage_priority": payload.triage_priority,
                    "triage_summary": payload.triage_summary,
                }
            )

            if commit:
                await self.db.commit()
                refreshed = await self.repo.get_by_id(appointment.id)
                assert refreshed is not None
                logger.info(
                    "Appointment requested appointment_id=%s patient_id=%s",
                    appointment.id,
                    patient_id,
                )
                return AppointmentResponse.model_validate(refreshed)

            await self.db.flush()
            return AppointmentResponse.model_validate(appointment)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning(
                "Integrity error requesting appointment patient_id=%s: %s",
                patient_id,
                exc,
            )
            raise ServiceError(
                status_code=409,
                detail="Conflict creating appointment request",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception(
                "Unexpected error requesting appointment patient_id=%s",
                patient_id,
            )
            raise ServiceError(
                status_code=500,
                detail="Database transaction failed",
            ) from exc

    async def list_requested_appointments(
        self,
        *,
        specialty_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[AppointmentResponse]:
        """Lists appointments currently waiting in REQUESTED status."""
        items = await self.repo.list_appointments(
            status=AppointmentStatus.REQUESTED,
            offset=offset,
            limit=limit,
        )
        if specialty_id is not None:
            items = [item for item in items if item.specialty_id == specialty_id]
        return [AppointmentResponse.model_validate(item) for item in items]

    async def list_patient_appointments(
        self,
        patient_id: int,
        *,
        status_filter: AppointmentStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[AppointmentResponse]:
        """Lists appointments for a specific patient."""
        items = await self.repo.list_appointments(
            patient_id=patient_id,
            status=status_filter,
            offset=offset,
            limit=limit,
        )
        return [AppointmentResponse.model_validate(item) for item in items]

    async def get_appointment(self, appointment_id: int) -> AppointmentResponse:
        appointment = await self._get_appointment_or_404(appointment_id)
        return AppointmentResponse.model_validate(appointment)

    async def list_all_appointments(
        self,
        *,
        patient_id: int | None = None,
        doctor_id: int | None = None,
        status_filter: AppointmentStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> list[AppointmentResponse]:
        """Lists appointments across the clinic for admin management."""
        items = await self.repo.list_appointments(
            patient_id=patient_id,
            doctor_id=doctor_id,
            status=status_filter,
            offset=offset,
            limit=limit,
        )
        return [AppointmentResponse.model_validate(item) for item in items]

    async def accept_and_assign_appointment(
        self,
        appointment_id: int,
        admin_id: int,
        payload: AppointmentScheduleUpdate,
        *,
        procedure_price: Decimal | None = None,
        procedure_name: str | None = None,
        commit: bool = True,
    ) -> AppointmentResponse:
        """Accepts a REQUESTED appointment, assigns doctor/schedule, and creates BillingCharge."""
        try:
            appointment = await self._get_appointment_or_404(
                appointment_id,
                for_update=True,
            )
            if appointment.status != AppointmentStatus.REQUESTED:
                raise ServiceError(
                    status_code=409,
                    detail=f"Cannot accept an appointment in {appointment.status.value} status",
                )

            if (
                payload.scheduled_end_at is not None
                and payload.scheduled_end_at <= payload.scheduled_start_at
            ):
                raise ServiceError(
                    status_code=422,
                    detail="scheduled_end_at must be greater than scheduled_start_at",
                )

            assigned_doctor_id = (
                payload.doctor_id
                if payload.doctor_id is not None
                else appointment.doctor_id
            )
            if assigned_doctor_id is None:
                raise ServiceError(
                    status_code=422,
                    detail="doctor_id is required to accept and assign an appointment",
                )

            await self._validate_doctor_assignment(assigned_doctor_id, appointment)

            procedure_id = (
                payload.procedure_id
                if payload.procedure_id is not None
                else appointment.procedure_id
            )

            updated = await self.repo.update_appointment(
                appointment,
                {
                    "doctor_id": assigned_doctor_id,
                    "procedure_id": procedure_id,
                    "scheduled_start_at": payload.scheduled_start_at,
                    "scheduled_end_at": payload.scheduled_end_at,
                    "confirmed_by_admin_id": admin_id,
                    "status": AppointmentStatus.CONFIRMED,
                },
            )

            final_amount = (
                payload.charge_amount
                if payload.charge_amount is not None
                else procedure_price
            )
            final_description = (
                payload.charge_description
                or procedure_name
                or f"Appointment #{updated.id}"
            )

            if final_amount is not None and final_amount > Decimal("0.00"):
                existing_charge = await self.billing_service.billing_repo.get_charge_by_source(
                    BillingSourceType.APPOINTMENT,
                    updated.id,
                )
                if existing_charge is None:
                    await self.billing_service.register_charge(
                        patient_id=updated.patient_id,
                        source_type=BillingSourceType.APPOINTMENT,
                        source_id=updated.id,
                        description=final_description,
                        amount=final_amount,
                    )

            if commit:
                await self.db.commit()
                refreshed = await self.repo.get_by_id(updated.id)
                assert refreshed is not None
                logger.info(
                    "Appointment accepted appointment_id=%s doctor_id=%s admin_id=%s",
                    updated.id,
                    assigned_doctor_id,
                    admin_id,
                )
                return AppointmentResponse.model_validate(refreshed)

            await self.db.flush()
            return AppointmentResponse.model_validate(updated)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning(
                "Integrity error accepting appointment_id=%s: %s",
                appointment_id,
                exc,
            )
            raise ServiceError(
                status_code=409,
                detail="Conflict accepting appointment",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception(
                "Unexpected error accepting appointment_id=%s",
                appointment_id,
            )
            raise ServiceError(
                status_code=500,
                detail="Database transaction failed",
            ) from exc

    async def cancel_patient_appointment(
        self,
        appointment_id: int,
        patient_id: int,
        *,
        commit: bool = True,
    ) -> AppointmentResponse:
        """Cancels an appointment after locking the row and verifying patient ownership."""
        try:
            appointment = await self._get_appointment_or_404(
                appointment_id,
                for_update=True,
            )
            if appointment.patient_id != patient_id:
                raise ServiceError(
                    status_code=403,
                    detail="You are not allowed to modify this appointment",
                )

            self._validate_status_transition(
                appointment.status,
                AppointmentStatus.CANCELLED,
            )

            if appointment.status != AppointmentStatus.CANCELLED:
                await self.billing_service.cancel_charge(
                    source_type=BillingSourceType.APPOINTMENT,
                    source_id=appointment.id,
                )

            updated = await self.repo.update_appointment(
                appointment,
                {"status": AppointmentStatus.CANCELLED},
            )

            if commit:
                await self.db.commit()
                refreshed = await self.repo.get_by_id(updated.id)
                assert refreshed is not None
                logger.info(
                    "Appointment cancelled by patient appointment_id=%s patient_id=%s",
                    updated.id,
                    patient_id,
                )
                return AppointmentResponse.model_validate(refreshed)

            await self.db.flush()
            return AppointmentResponse.model_validate(updated)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception(
                "Unexpected error cancelling appointment_id=%s patient_id=%s",
                appointment_id,
                patient_id,
            )
            raise ServiceError(
                status_code=500,
                detail="Database transaction failed",
            ) from exc

    async def update_appointment(
        self,
        appointment_id: int,
        payload: AppointmentUpdate,
        *,
        commit: bool = True,
    ) -> AppointmentResponse:
        """Updates appointment fields, reschedules time/doctor, and syncs billing if needed."""
        try:
            appointment = await self._get_appointment_or_404(
                appointment_id,
                for_update=True,
            )

            next_status = (
                payload.status
                if payload.status is not None
                else appointment.status
            )
            self._validate_status_transition(appointment.status, next_status)

            next_doctor_id = (
                payload.doctor_id
                if payload.doctor_id is not None
                else appointment.doctor_id
            )
            if payload.doctor_id is not None and payload.doctor_id != appointment.doctor_id:
                await self._validate_doctor_assignment(payload.doctor_id, appointment)

            next_start = (
                payload.scheduled_start_at
                if payload.scheduled_start_at is not None
                else appointment.scheduled_start_at
            )
            next_end = (
                payload.scheduled_end_at
                if payload.scheduled_end_at is not None
                else appointment.scheduled_end_at
            )
            if next_start is not None and next_end is not None and next_end <= next_start:
                raise ServiceError(
                    status_code=422,
                    detail="scheduled_end_at must be greater than scheduled_start_at",
                )

            if (
                next_status == AppointmentStatus.CANCELLED
                and appointment.status != AppointmentStatus.CANCELLED
            ):
                await self.billing_service.cancel_charge(
                    source_type=BillingSourceType.APPOINTMENT,
                    source_id=appointment.id,
                )

            update_fields: dict = {
                "doctor_id": next_doctor_id,
                "scheduled_start_at": next_start,
                "scheduled_end_at": next_end,
                "status": next_status,
            }
            if payload.procedure_id is not None:
                update_fields["procedure_id"] = payload.procedure_id
            if payload.patient_notes is not None:
                update_fields["patient_notes"] = payload.patient_notes
            if payload.triage_priority is not None:
                update_fields["triage_priority"] = payload.triage_priority
            if payload.triage_summary is not None:
                update_fields["triage_summary"] = payload.triage_summary

            updated = await self.repo.update_appointment(appointment, update_fields)

            if (
                next_status != AppointmentStatus.CANCELLED
                and payload.charge_amount is not None
                and payload.charge_amount > Decimal("0.00")
            ):
                existing_charge = await self.billing_service.billing_repo.get_charge_by_source(
                    BillingSourceType.APPOINTMENT,
                    updated.id,
                )
                if existing_charge is not None:
                    await self.billing_service.cancel_charge(
                        source_type=BillingSourceType.APPOINTMENT,
                        source_id=updated.id,
                    )
                await self.billing_service.register_charge(
                    patient_id=updated.patient_id,
                    source_type=BillingSourceType.APPOINTMENT,
                    source_id=updated.id,
                    description=payload.charge_description or f"Appointment #{updated.id}",
                    amount=payload.charge_amount,
                )

            if commit:
                await self.db.commit()
                refreshed = await self.repo.get_by_id(updated.id)
                assert refreshed is not None
                logger.info(
                    "Appointment updated appointment_id=%s doctor_id=%s status=%s",
                    updated.id,
                    updated.doctor_id,
                    updated.status.value,
                )
                return AppointmentResponse.model_validate(refreshed)

            await self.db.flush()
            return AppointmentResponse.model_validate(updated)
        except ServiceError:
            if commit:
                await self.db.rollback()
            raise
        except IntegrityError as exc:
            if commit:
                await self.db.rollback()
            logger.warning(
                "Integrity error updating appointment_id=%s: %s",
                appointment_id,
                exc,
            )
            raise ServiceError(
                status_code=409,
                detail="Conflict updating appointment",
            ) from exc
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception(
                "Unexpected error updating appointment_id=%s",
                appointment_id,
            )
            raise ServiceError(
                status_code=500,
                detail="Database transaction failed",
            ) from exc

    async def dispatch_attendance_reminders(
        self,
        *,
        hours_ahead: int = 24,
        window_minutes: int = 15,
        reminder_type: ReminderType = ReminderType.BEFORE_24H,
        channel: ReminderChannel = ReminderChannel.EMAIL,
        commit: bool = True,
    ) -> int:
        """Finds confirmed appointments ~24h ahead, sends email reminders, and logs them."""
        now = datetime.now(timezone.utc)
        target_start = now + timedelta(hours=hours_ahead)
        target_end = target_start + timedelta(minutes=window_minutes)

        try:
            appointments = await self.repo.list_confirmed_in_reminder_window(
                window_start=target_start,
                window_end=target_end,
            )

            patient_ids = list({appt.patient_id for appt in appointments})
            patients_cache = await self.repo.get_patients_by_ids(patient_ids)

            sent_count = 0
            for appt in appointments:
                if appt.scheduled_start_at is None:
                    continue

                existing_reminder = next(
                    (
                        r
                        for r in (appt.reminders or [])
                        if r.reminder_type == reminder_type and r.channel == channel
                    ),
                    None,
                )
                if existing_reminder and existing_reminder.status == ReminderStatus.SENT:
                    continue

                patient = patients_cache.get(appt.patient_id)
                to_email = getattr(patient, "email", None)
                if not to_email:
                    logger.warning(
                        "Skipping 24h reminder: missing patient email appointment_id=%s patient_id=%s",
                        appt.id,
                        appt.patient_id,
                    )
                    continue

                patient_name = (
                    getattr(patient, "full_name", None)
                    or getattr(patient, "name", None)
                    or "Paciente"
                )

                local_dt = appt.scheduled_start_at.astimezone(_CLINIC_TZ)
                scheduled_str = local_dt.strftime("%d/%m/%Y a las %I:%M %p")

                try:
                    await send_email_reminder(
                        to_email=to_email,
                        patient_name=patient_name,
                        appointment_id=appt.id,
                        scheduled_start_at_str=scheduled_str,
                    )
                except ServiceError:
                    logger.exception(
                        "Failed sending 24h reminder appointment_id=%s patient_id=%s",
                        appt.id,
                        appt.patient_id,
                    )
                    continue

                sent_timestamp = datetime.now(timezone.utc)
                if existing_reminder is not None:
                    await self.repo.update_reminder(
                        existing_reminder,
                        {
                            "status": ReminderStatus.SENT,
                            "sent_at": sent_timestamp,
                        },
                    )
                else:
                    await self.repo.create_reminder(
                        {
                            "appointment_id": appt.id,
                            "reminder_type": reminder_type,
                            "channel": channel,
                            "status": ReminderStatus.SENT,
                            "sent_at": sent_timestamp,
                        }
                    )

                logger.info(
                    "24h attendance reminder sent appointment_id=%s patient_id=%s",
                    appt.id,
                    appt.patient_id,
                )
                sent_count += 1

            if commit:
                await self.db.commit()
            else:
                await self.db.flush()

            return sent_count
        except Exception as exc:
            if commit:
                await self.db.rollback()
            logger.exception("Failed dispatching 24h attendance reminders: %s", exc)
            raise ServiceError(
                status_code=500,
                detail="Failed to process attendance reminders",
            ) from exc