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

# Busca automáticamente archivos tasks.py dentro de cada módulo indicado
celery_app.autodiscover_tasks([
    "app.modules.auth",
    "app.modules.appointments",
    "app.modules.clinical",
])

celery_app.conf.beat_schedule = {

}