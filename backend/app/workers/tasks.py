from __future__ import annotations

import logging
from datetime import timedelta
from uuid import UUID

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models import Booking, Notification, User
from app.services.booking import expire_due_holds
from app.services.notifications import notify
from app.utils.time import utcnow
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.tasks.expire_booking_holds")
def expire_booking_holds() -> int:
    db = SessionLocal()
    try:
        count = expire_due_holds(db)
        db.commit()
        return count
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.send_session_reminders")
def send_session_reminders() -> int:
    db = SessionLocal()
    try:
        now = utcnow()
        horizon = now + timedelta(hours=24)
        bookings = db.scalars(
            select(Booking).where(
                Booking.status == "CONFIRMED",
                Booking.starts_at >= now,
                Booking.starts_at <= horizon,
            )
        ).all()
        sent = 0
        for booking in bookings:
            exists = db.scalar(
                select(Notification.id).where(
                    Notification.type == "REMINDER",
                    Notification.payload["booking_id"].as_string() == str(booking.id),
                )
            )
            if exists is not None:
                continue
            user_ids = []
            if booking.client_id is not None:
                from app.models import Client

                client = db.get(Client, booking.client_id)
                if client and client.user_id:
                    user_ids.append(client.user_id)
            if booking.photographer_id is not None:
                from app.models import Employee

                employee = db.get(Employee, booking.photographer_id)
                if employee:
                    user_ids.append(employee.user_id)
            if not user_ids:
                continue
            notify(
                db,
                organization_id=booking.organization_id,
                user_ids=user_ids,
                type_="REMINDER",
                title="Напоминание о фотосессии",
                body="Фотосессия начнётся в ближайшие 24 часа",
                payload={"booking_id": str(booking.id)},
            )
            sent += 1
        db.commit()
        return sent
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.dispatch_push")
def dispatch_push(notification_id: str) -> None:
    db = SessionLocal()
    try:
        row = db.get(Notification, UUID(notification_id))
        if row is None:
            return
        user = db.get(User, row.user_id)
        if user is None or not user.fcm_token:
            return
        from app.integrations.fcm import send_push

        send_push(token=user.fcm_token, title=row.title, body=row.body, data=row.payload or {})
    except Exception:
        logger.exception("Не удалось отправить push")
    finally:
        db.close()
