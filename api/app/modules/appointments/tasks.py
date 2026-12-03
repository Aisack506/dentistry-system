import asyncio
import logging

from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.modules.appointments.repositories import AppointmentRepository
from app.modules.appointments.services import AppointmentService

logger = logging.getLogger(__name__)


async def _run_24h_attendance_reminders(
    hours_ahead: int = 24,
    window_minutes: int = 15,
) -> int:
    async with AsyncSessionLocal() as db:
        repo = AppointmentRepository(db)
        service = AppointmentService(
            db=db,
            appointment_repo=repo,
            doctor_service=None,  # type: ignore[arg-type]
            billing_service=None,  # type: ignore[arg-type]
        )
        return await service.dispatch_attendance_reminders(
            hours_ahead=hours_ahead,
            window_minutes=window_minutes,
            commit=True,
        )


@celery_app.task(
    name="app.modules.appointments.tasks.send_24h_attendance_reminders",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def send_24h_attendance_reminders(
    self,
    hours_ahead: int = 24,
    window_minutes: int = 15,
) -> int:
    """Celery task that sends attendance reminders 24 hours before confirmed appointments."""
    sent = asyncio.run(
        _run_24h_attendance_reminders(
            hours_ahead=hours_ahead,
            window_minutes=window_minutes,
        )
    )
    logger.info("24h attendance reminders dispatched count=%s", sent)
    return sent