from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO
from zoneinfo import ZoneInfo

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models import Client, Employee, Organization, Service, ServiceCategory, User
from app.services.catalog import add_addon, create_service, ensure_default_categories
from app.services.clients import create_client
from app.services.employees import create_employee, replace_schedule
from app.services.expenses import create_expense
from app.services.galleries import create_gallery, publish, upload_photo
from app.services.loyalty import adjust
from app.services.orders import create_order, register_payment, transition
from app.services.rbac_sync import set_user_roles, sync_rbac
from app.services.retouch import create_task
from app.services.reviews import create_review
from app.services.studios import add_zone, create_studio
from app.utils.contacts import normalize_email, normalize_phone

logger = logging.getLogger(__name__)
TZ = ZoneInfo("Europe/Moscow")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    db = SessionLocal()
    try:
        sync_rbac(db)
        if settings.is_production and settings.seed_demo_data:
            logger.warning("SEED_DEMO_DATA игнорируется при APP_ENV=production")
        if settings.is_development and settings.seed_demo_data:
            _demo(db)
        else:
            _bootstrap(db)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _bootstrap(db: Session) -> None:
    settings = get_settings()
    values = (
        settings.bootstrap_organization_name,
        settings.bootstrap_organization_slug,
        settings.bootstrap_owner_email,
        settings.bootstrap_owner_password,
        settings.bootstrap_owner_name,
    )
    if not all(values):
        return
    if db.scalar(select(Organization).where(Organization.slug == settings.bootstrap_organization_slug)):
        return
    org = Organization(
        name=settings.bootstrap_organization_name,
        slug=settings.bootstrap_organization_slug,
        timezone="Europe/Moscow",
    )
    db.add(org)
    db.flush()
    ensure_default_categories(db, org.id)
    owner = User(
        organization_id=org.id,
        full_name=settings.bootstrap_owner_name,
        email=normalize_email(settings.bootstrap_owner_email),
        password_hash=hash_password(settings.bootstrap_owner_password),
    )
    db.add(owner)
    db.flush()
    set_user_roles(db, owner.id, ["OWNER"])
    db.add(Employee(organization_id=org.id, user_id=owner.id, position="Руководитель", is_active=True))
    logger.info("Создана организация %s и руководитель", org.slug)


def _demo(db: Session) -> None:
    settings = get_settings()
    if not settings.demo_password:
        raise SystemExit("Для демонстрационных данных задайте DEMO_PASSWORD в окружении")
    if db.scalar(select(Organization).where(Organization.slug == settings.default_organization_slug)):
        logger.info("Демонстрационная организация уже существует")
        return
    org = Organization(
        name="Фотостудия «Свет»",
        slug=settings.default_organization_slug,
        phone="+74951234567",
        email="hello@demo.studio",
        address="Москва, ул. Примерная, 10",
        timezone="Europe/Moscow",
        description="Демонстрационная фотостудия для локального запуска.",
    )
    db.add(org)
    db.flush()
    ensure_default_categories(db, org.id)
    owner = _owner_actor(db, org)
    _staff(db, org, "Мария Соколова", "admin@demo.studio", "+79010000002", ["ADMIN"], "Администратор")
    photographers = [
        _employee_for(db, _staff(db, org, "Илья Орлов", "photo1@demo.studio", "+79010000003", ["PHOTOGRAPHER"], "Фотограф")),
        _employee_for(db, _staff(db, org, "Кирилл Лебедев", "photo2@demo.studio", "+79010000004", ["PHOTOGRAPHER"], "Фотограф")),
        _employee_for(db, _staff(db, org, "Ева Морозова", "photo3@demo.studio", "+79010000005", ["PHOTOGRAPHER"], "Фотограф")),
    ]
    retouchers = [
        _employee_for(db, _staff(db, org, "Павел Никитин", "retouch1@demo.studio", "+79010000006", ["RETOUCHER"], "Ретушёр")),
        _employee_for(db, _staff(db, org, "Ольга Ким", "retouch2@demo.studio", "+79010000007", ["RETOUCHER"], "Ретушёр")),
    ]
    week = [
        {"weekday": day, "start_time": time(10, 0), "end_time": time(20, 0), "is_day_off": False} for day in range(7)
    ]
    for employee in photographers + retouchers:
        replace_schedule(db, owner, employee.id, week)

    categories = {
        row.code: row
        for row in db.scalars(select(ServiceCategory).where(ServiceCategory.organization_id == org.id)).all()
    }
    catalog = [
        ("Свадебный день", "WEDDING", "45000", 480, "Полный день съёмки торжества."),
        ("Индивидуальный портрет", "INDIVIDUAL", "4500", 60, "Портрет в студии или на улице."),
        ("Семейная история", "FAMILY", "8000", 90, "Съёмка семьи в одном образе."),
        ("Детский портрет", "CHILDREN", "5000", 60, "Живая съёмка ребёнка."),
        ("Предметный каталог", "PRODUCT", "7000", 90, "Съёмка товаров для магазина."),
        ("Деловой портрет", "BUSINESS", "4000", 45, "Портрет для резюме и сайта."),
        ("Аренда белого зала", "STUDIO_RENTAL", "3000", 60, "Самостоятельная аренда зала."),
        ("Съёмка в ожидании", "INDIVIDUAL", "6500", 75, "Портрет будущей мамы."),
        ("Выпускной альбом", "CHILDREN", "5500", 60, "Съёмка выпускника."),
        ("Контент для бренда", "PRODUCT", "12000", 120, "Серия кадров для соцсетей."),
    ]
    services = []
    for name, code, price, duration, description in catalog:
        services.append(
            _reload_service(
                db,
                create_service(
                    db,
                    owner,
                    {
                        "category_id": categories[code].id,
                        "name": name,
                        "description": description,
                        "price": Decimal(price),
                        "duration_minutes": duration,
                        "is_active": True,
                    },
                )["id"],
            )
        )
    portrait = services[1]
    add_addon(db, owner, portrait.id, {"name": "Дополнительный образ", "description": None, "price": Decimal("2000"), "extra_minutes": 30})
    add_addon(db, owner, portrait.id, {"name": "Печать 10 фото", "description": None, "price": Decimal("1500"), "extra_minutes": 0})

    studios = []
    for name, capacity, description in (
        ("Белый зал", 8, "Светлый циклорамный зал."),
        ("Лофт", 15, "Кирпич, окна и диван."),
        ("Чёрная циклорама", 6, "Тёмный фон для портретов."),
    ):
        created = create_studio(db, owner, {"name": name, "description": description, "capacity": capacity})
        add_zone(db, owner, created["id"], f"{name}: окно", "Естественный свет")
        add_zone(db, owner, created["id"], f"{name}: фон", "Постановочный свет")
        studios.append(created)

    clients = []
    for index, name in enumerate(
        (
            "София Иванова",
            "Артём Кузнецов",
            "Елена Петрова",
            "Никита Волков",
            "Дарья Смирнова",
            "Михаил Егоров",
            "Алина Федорова",
            "Роман Белов",
        ),
        start=1,
    ):
        clients.append(_client_user(db, org, name, f"client{index}@demo.studio", f"+790200000{index:02d}"))
    for index, name in enumerate(("Ольга Новикова", "Павел Орлов", "Инна Зайцева", "Глеб Макаров"), start=1):
        created = create_client(
            db,
            owner,
            full_name=name,
            phone=f"+790300000{index:02d}",
            email=f"walkin{index}@demo.studio",
            birth_date=None,
            comments="Клиент записан администратором.",
            preferences="Спокойный свет, без вспышки в лицо.",
        )
        clients.append(db.get(Client, created["id"]))

    adjust(db, owner, clients[0].id, Decimal("500.00"), "Приветственные бонусы")
    orders = []
    for index in range(24):
        offset = -40 + index * 2
        starts = datetime.combine(date.today() + timedelta(days=offset), time(12, 0), tzinfo=TZ)
        service = services[0] if index == 6 else services[(index % 9) + 1]
        bonus = Decimal("200.00") if index == 0 else Decimal("0")
        order = create_order(
            db,
            actor=owner,
            client_id=clients[index % len(clients)].id,
            service_id=service.id,
            studio_id=studios[index % len(studios)]["id"],
            photographer_id=None if service.category.code == "STUDIO_RENTAL" else photographers[index % 3].id,
            starts_at=starts,
            addon_ids=[],
            comment="Демонстрационный заказ",
            bonus_to_spend=bonus,
            prepayment_required=Decimal("0"),
            status="CONFIRMED",
            allow_past=True,
        )
        orders.append(order)

    for index, order in enumerate(orders):
        if index in {1, 4}:
            transition(db, owner, order.id, "CANCELLED", "Клиент перенёс планы")
        elif index in {18, 19}:
            transition(db, owner, order.id, "SHOOTING_COMPLETED", None)
            gallery = create_gallery(db, owner, order_id=order.id, title=f"Исходники {order.number}")
            upload_photo(
                db,
                owner,
                gallery["id"],
                kind="ORIGINAL",
                filename="original.jpg",
                content_type="image/jpeg",
                data=_jpeg((40, 40, 48)),
            )
            create_task(db, owner, order_id=order.id, assignee_id=retouchers[index % 2].id, due_at=datetime.now(TZ) + timedelta(days=3), comment="Нужна естественная кожа")
        elif index >= 20:
            if index == 22:
                register_payment(db, owner, order_id=order.id, amount=Decimal("1000.00"), method="CASHLESS", kind="PREPAYMENT", comment="Предоплата")
        else:
            for status in ("SHOOTING_COMPLETED", "PROCESSING", "READY", "COMPLETED"):
                order = transition(db, owner, order.id, status, None)
            register_payment(
                db,
                owner,
                order_id=order.id,
                amount=order.total_price,
                method="CASH" if index % 2 == 0 else "CASHLESS",
                kind="PAYMENT",
                comment="Оплата заказа",
            )
            if index < 5:
                client_user = db.get(User, clients[index % 8].user_id)
                create_review(db, client_user, order_id=order.id, rating=4 + (index % 2), text="Спасибо, фотографии очень тёплые.")
            if index < 3:
                gallery = create_gallery(db, owner, order_id=order.id, title=f"Галерея {order.number}")
                upload_photo(
                    db,
                    owner,
                    gallery["id"],
                    kind="RETOUCHED",
                    filename="ready.jpg",
                    content_type="image/jpeg",
                    data=_jpeg((108, 74, 182)),
                )
                publish(db, owner, gallery["id"], None)

    for category, amount, description, day in (
        ("Аренда", "85000", "Аренда помещения студии", date.today().replace(day=1)),
        ("Реквизит", "6400", "Фон и бумага", date.today() - timedelta(days=12)),
        ("Реклама", "12000", "Продвижение в соцсетях", date.today() - timedelta(days=20)),
        ("Расходники", "2300", "Батареи и карты памяти", date.today() - timedelta(days=6)),
        ("Клининг", "4500", "Уборка залов", date.today() - timedelta(days=3)),
    ):
        create_expense(db, owner, category=category, amount=Decimal(amount), description=description, occurred_on=day)
    logger.info("Демонстрационные пользователи созданы. Пароль задан переменной DEMO_PASSWORD.")
    logger.info("Руководитель: owner@demo.studio, администратор: admin@demo.studio, клиент: client1@demo.studio")


def _employee_for(db: Session, user: User) -> Employee:
    return db.scalar(select(Employee).where(Employee.user_id == user.id))


def _staff(db: Session, org: Organization, name: str, email: str, phone: str, roles: list[str], position: str) -> User:
    created = create_employee(
        db,
        _owner_actor(db, org),
        {
            "full_name": name,
            "email": email,
            "phone": phone,
            "password": get_settings().demo_password,
            "position": position,
            "bio": None,
            "hire_date": date(2023, 4, 1),
            "roles": roles,
        },
    )
    return db.get(User, created["user_id"])


def _owner_actor(db: Session, org: Organization) -> User:
    owner = db.scalar(select(User).where(User.organization_id == org.id, User.email == "owner@demo.studio"))
    if owner is None:
        owner = User(
            organization_id=org.id,
            full_name="Анна Власова",
            email="owner@demo.studio",
            phone="+79010000001",
            password_hash=hash_password(get_settings().demo_password),
        )
        db.add(owner)
        db.flush()
        set_user_roles(db, owner.id, ["OWNER"])
        db.add(Employee(organization_id=org.id, user_id=owner.id, position="Руководитель", hire_date=date(2022, 1, 15), is_active=True))
        db.flush()
    return owner


def _client_user(db: Session, org: Organization, name: str, email: str, phone: str) -> Client:
    user = User(
        organization_id=org.id,
        full_name=name,
        email=normalize_email(email),
        phone=normalize_phone(phone),
        password_hash=hash_password(get_settings().demo_password),
    )
    db.add(user)
    db.flush()
    set_user_roles(db, user.id, ["CLIENT"])
    client = Client(
        organization_id=org.id,
        user_id=user.id,
        full_name=name,
        email=user.email,
        phone=user.phone,
        preferences="Сохранять естественные цвета.",
        registered_at=datetime.now(TZ) - timedelta(days=80),
    )
    db.add(client)
    db.flush()
    from app.services.loyalty import get_or_create_account

    get_or_create_account(db, client)
    return client


def _reload_service(db: Session, service_id: uuid.UUID) -> Service:
    from sqlalchemy.orm import selectinload

    return db.scalar(select(Service).options(selectinload(Service.category)).where(Service.id == service_id))


def _jpeg(color: tuple[int, int, int]) -> bytes:
    image = Image.new("RGB", (960, 640), color)
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()


if __name__ == "__main__":
    main()
