from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery("photography_crm", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=3,
    beat_schedule={
        "expire-booking-holds": {"task": "app.workers.tasks.expire_booking_holds", "schedule": 60.0},
        "session-reminders": {"task": "app.workers.tasks.send_session_reminders", "schedule": 300.0},
    },
)
celery_app.autodiscover_tasks(["app.workers"])
