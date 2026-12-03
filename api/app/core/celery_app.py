from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "dentistry_tasks",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="America/Caracas",
    enable_utc=True,
)

celery_app.autodiscover_tasks([
    "app.modules.auth",
    "app.modules.appointments",
    "app.modules.clinical",
])

celery_app.conf.beat_schedule = {
    "send-24h-attendance-reminders": {
        "task": "app.modules.appointments.tasks.send_24h_attendance_reminders",
        "schedule": crontab(minute="*/15"),
        "kwargs": {
            "hours_ahead": 24,
            "window_minutes": 15,
        },
    },
}