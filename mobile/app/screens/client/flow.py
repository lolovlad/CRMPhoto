from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from app.components.kit import (
    Chip,
    Hero,
    MetricTile,
    PhotoGrid,
    PhotoTile,
    PrimaryButton,
    SecondaryButton,
    ServiceCard,
    StatusBadge,
    Stepper,
    TimeSlot,
    ask,
    body,
    gap,
    grid,
    info_row,
    line,
)
from app.components.ui import AppScreen, field
from app.screens.common import CLIENT_NAV
from app.theme import (
    ACTIVE_BOOKING,
    CLIENT_CANCEL,
    MONTHS_NOM,
    MUTED,
    WEEKDAYS,
    money,
    parse_dt,
    short_date,
    time_hm,
    when_label,
)
from app.components.kit import BookingCard, OrderCard
from app.theme import first_name, greeting


def _items(page):
    if isinstance(page, dict):
        return page.get("items") or []
    return list(page or [])


def _aware(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment
    return moment.astimezone().replace(tzinfo=None)


class ClientHome(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="client_home", **kwargs)

    def on_pre_enter(self):
        self.set_nav(CLIENT_NAV)
        self.work(self.load, self.render)

    def load(self):
        api = self.crm().api
        profile = self.crm().store.session()["profile"]
        orders = api.request("GET", "/orders?size=50")
        services = api.request("GET", "/services") or []
        galleries = []
        notes = []
        try:
            galleries = api.request("GET", "/galleries") or []
        except Exception:
            galleries = []
        try:
            notes = api.request("GET", "/notifications") or []
        except Exception:
            notes = []
        return {"profile": profile, "orders": orders, "services": services, "galleries": galleries, "notes": notes}

    def render(self, data):
        self.clear()
        profile = data["profile"] or {}
        name = first_name(profile.get("full_name"))
        orders = _items(data["orders"])
        upcoming = []
        for order in orders:
            if order.get("status") not in ACTIVE_BOOKING:
                continue
            moment = parse_dt(order.get("starts_at"))
            if moment is None:
                continue
            upcoming.append((_aware(moment), order))
        upcoming.sort(key=lambda item: item[0])
        next_order = upcoming[0][1] if upcoming else None
        debt = sum(float(order.get("debt") or 0) for order in orders if order.get("status") != "CANCELLED")
        self.list_box.add_widget(line(date.today().strftime("%d.%m"), 13, MUTED, medium=True))
        self.list_box.add_widget(body(f"{greeting()}, {name}", 30, bold=True))
        self.list_box.add_widget(body("Студия держит ближайшую съёмку и готовые кадры под рукой.", 15, MUTED))
        cover = ""
        for gallery in data["galleries"]:
            photos = gallery.get("photos") or []
            if photos and photos[0].get("signed_url"):
                cover = photos[0]["signed_url"]
                break
        if next_order:
            kicker = "Ближайшая запись"
            title = next_order.get("service_name") or "Съёмка"
            subtitle = f"{when_label(next_order.get('starts_at'))} · {next_order.get('studio_name') or ''}"
            self.list_box.add_widget(
                Hero(kicker, title, subtitle, cover, lambda order=next_order: self.open_order(order), height=250)
            )
        else:
            self.list_box.add_widget(Hero("Студия", "Пора выбрать свет", "Свободные окна на ближайшие две недели", cover, lambda: self.open("categories"), height=230))
        self.list_box.add_widget(PrimaryButton("Записаться", lambda: self.open("categories"), accent=True))
        self.list_box.add_widget(
            grid(
                [
                    MetricTile("Заказы", str(len(orders))),
                    MetricTile("К оплате", money(debt)),
                ],
                2,
                92,
            )
        )
        unread = [note for note in data["notes"] if not note.get("is_read")]
        if unread:
            self.list_box.add_widget(SecondaryButton(f"Уведомления · {len(unread)}", lambda: self.open("notifications")))
        featured = (data["services"] or [None])[0]
        if featured:
            self.list_box.add_widget(body("Сейчас в студии", 13, MUTED, medium=True))
            self.list_box.add_widget(
                ServiceCard(
                    featured["name"],
                    featured.get("category_name") or "",
                    f"{money(featured['price'])} · {featured['duration_minutes']} мин",
                    lambda service=featured: self.choose(service),
                )
            )
        photos = []
        for gallery in data["galleries"]:
            for index, photo in enumerate(gallery.get("photos") or []):
                if not photo.get("signed_url"):
                    continue
                photos.append(PhotoTile(photo["signed_url"], lambda gallery=gallery, index=index: self.open_photo(gallery, index)))
                if len(photos) == 4:
                    break
            if len(photos) == 4:
                break
        if photos:
            self.list_box.add_widget(body("Последние кадры", 13, MUTED, medium=True))
            self.list_box.add_widget(PhotoGrid(photos))
            self.list_box.add_widget(SecondaryButton("Открыть галерею", lambda: self.open("client_galleries")))

    def choose(self, service):
        self.crm().draft = {"service": service, "addon_ids": []}
        self.open("service")

    def open_order(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "client_home"
        self.open("order_detail")

    def open_photo(self, gallery, index):
        self.crm().draft["gallery"] = gallery
        self.crm().draft["photo_index"] = index
        self.crm().draft["order_id"] = gallery.get("order_id")
        self.open("photo")


class ClientBookings(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="client_bookings", **kwargs)

    def on_pre_enter(self):
        self.set_nav(CLIENT_NAV)
        self.work(lambda: self.crm().api.request("GET", "/orders?size=50"), self.render)

    def render(self, page):
        self.clear()
        self.list_box.add_widget(body("Записи", 32, bold=True))
        self.list_box.add_widget(body("То, что ещё впереди или ждёт подтверждения.", 15, MUTED))
        rows = []
        for order in _items(page):
            if order.get("status") not in ACTIVE_BOOKING | {"SHOOTING_COMPLETED"}:
                continue
            moment = parse_dt(order.get("starts_at"))
            rows.append((moment or datetime.max, order))
        rows.sort(key=lambda item: item[0])
        if not rows:
            self.empty("Записей нет", "Выберите услугу, зал и свободное окно.", "Записаться", lambda: self.open("categories"), "calendar-blank-outline")
            return
        for moment, order in rows:
            self.list_box.add_widget(
                BookingCard(
                    moment.day if moment and moment.year < 9999 else "—",
                    MONTHS_NOM[moment.month - 1][:3] if moment and moment.year < 9999 else "",
                    order.get("service_name") or "Съёмка",
                    f"{time_hm(order.get('starts_at'))} · {order.get('studio_name') or ''}",
                    order.get("status"),
                    lambda order=order: self.open_order(order),
                )
            )
            if order.get("status") in CLIENT_CANCEL:
                self.list_box.add_widget(
                    SecondaryButton(
                        "Отменить",
                        lambda order=order: ask(
                            "Отменить запись?",
                            f"{order.get('service_name')} · {when_label(order.get('starts_at'))}",
                            "Отменить",
                            lambda order=order: self.cancel(order),
                            danger=True,
                        ),
                    )
                )

    def open_order(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "client_bookings"
        self.open("order_detail")

    def cancel(self, order):
        self.work(
            lambda: self.crm().api.request("POST", f"/orders/{order['id']}/transition", json={"status": "CANCELLED"}),
            lambda *_args: self.on_pre_enter(),
        )


class CategoriesScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Услуга", name="categories", **kwargs)
        self._categories = []
        self._category_id = None

    def on_pre_enter(self):
        self.enable_back("client_home")
        self.work(lambda: self.crm().api.request("GET", "/service-categories"), self._loaded)

    def _loaded(self, rows):
        self._categories = rows or []
        self._load_services()

    def _load_services(self):
        path = "/services" + (f"?category_id={self._category_id}" if self._category_id else "")
        self.work(lambda: self.crm().api.request("GET", path), self.render)

    def render(self, services):
        self.clear()
        self.list_box.add_widget(Stepper(0))
        self.list_box.add_widget(body("Что снимаем", 28, bold=True))
        chips = [Chip("Все", lambda: self.pick_category(None), selected=self._category_id is None)]
        for row in self._categories:
            chips.append(Chip(row["name"], lambda row=row: self.pick_category(row["id"]), selected=row["id"] == self._category_id))
        self.list_box.add_widget(grid(chips, 2, 40))
        if not services:
            self.empty("Услуг нет", "В этой категории пока ничего не опубликовано.", icon="camera-outline")
            return
        for service in services:
            self.list_box.add_widget(
                ServiceCard(
                    service["name"],
                    service.get("category_name") or "",
                    f"{money(service['price'])} · {service['duration_minutes']} мин",
                    lambda service=service: self.pick(service),
                )
            )

    def pick_category(self, category_id):
        self._category_id = category_id
        self._load_services()

    def pick(self, service):
        self.crm().draft = {"service": service, "addon_ids": []}
        self.open("service")


class ServiceScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Услуга", name="service", **kwargs)

    def on_pre_enter(self):
        self.enable_back("categories")
        service = self.crm().draft.get("service")
        if not service:
            self.open("categories")
            return
        self.clear()
        selected = set(self.crm().draft.get("addon_ids") or [])
        self.list_box.add_widget(Stepper(0))
        self.list_box.add_widget(body(service["name"], 28, bold=True))
        self.list_box.add_widget(body(service.get("description") or "Параметры можно дополнить перед выбором зала.", 15, MUTED))
        self.list_box.add_widget(line(f"{money(service['price'])} · {service['duration_minutes']} мин", 16, bold=True))
        addons = service.get("addons") or []
        if addons:
            self.list_box.add_widget(body("Дополнительно", 13, MUTED, medium=True))
            for addon in addons:
                mark = "Выбрано" if addon["id"] in selected else "Добавить"
                self.list_box.add_widget(
                    ServiceCard(
                        addon["name"],
                        mark,
                        f"{money(addon['price'])} · +{addon['extra_minutes']} мин",
                        lambda addon=addon: self.toggle(addon),
                        selected=addon["id"] in selected,
                    )
                )
        self.list_box.add_widget(PrimaryButton("Дальше · место", lambda: self.open("booking_place"), accent=True))

    def toggle(self, addon):
        ids = list(self.crm().draft.get("addon_ids") or [])
        if addon["id"] in ids:
            ids.remove(addon["id"])
        else:
            ids.append(addon["id"])
        self.crm().draft["addon_ids"] = ids
        self.on_pre_enter()


class BookingPlaceScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Место", name="booking_place", **kwargs)
        self._data = {"studios": [], "photographers": []}

    def on_pre_enter(self):
        self.enable_back("service")
        if "service" not in self.crm().draft:
            self.open("categories")
            return
        self.work(self.load, self.render)

    def load(self):
        api = self.crm().api
        return {"studios": api.request("GET", "/studios"), "photographers": api.request("GET", "/bookings/photographers")}

    def render(self, data):
        self._data = data
        self.clear()
        draft = self.crm().draft
        service = draft["service"]
        rental = service.get("category_code") == "STUDIO_RENTAL"
        self.list_box.add_widget(Stepper(1))
        self.list_box.add_widget(body("Где и с кем", 28, bold=True))
        self.list_box.add_widget(body(service["name"], 15, MUTED))
        self.list_box.add_widget(body("Зал", 13, MUTED, medium=True))
        studios = [studio for studio in data["studios"] if not studio.get("is_blocked") and studio.get("is_active", True)]
        if not studios:
            self.empty("Залы закрыты", "Сейчас нет доступного помещения.", icon="storefront-outline")
            return
        for studio in studios:
            chosen = (draft.get("studio") or {}).get("id") == studio["id"]
            self.list_box.add_widget(
                ServiceCard(
                    studio["name"],
                    studio.get("description") or ("Выбран" if chosen else "Свободен для записи"),
                    "Выбран" if chosen else "Выбрать",
                    lambda studio=studio: self.pick_studio(studio),
                    selected=chosen,
                )
            )
        if not rental:
            self.list_box.add_widget(body("Фотограф", 13, MUTED, medium=True))
            people = data["photographers"] or []
            if not people:
                self.list_box.add_widget(body("Свободных фотографов нет.", 14, MUTED))
            for person in people:
                chosen = (draft.get("photographer") or {}).get("id") == person["id"]
                self.list_box.add_widget(
                    ServiceCard(
                        person["full_name"],
                        "Фотограф",
                        "Выбран" if chosen else "Выбрать",
                        lambda person=person: self.pick_photo(person),
                        selected=chosen,
                    )
                )
        self.list_box.add_widget(PrimaryButton("Дальше · дата", self.next_step, accent=True))

    def pick_studio(self, studio):
        self.crm().draft["studio"] = studio
        self.render(self._data)

    def pick_photo(self, person):
        self.crm().draft["photographer"] = person
        self.render(self._data)

    def next_step(self):
        draft = self.crm().draft
        if "studio" not in draft:
            self.show("Выберите зал.")
            return
        if draft["service"].get("category_code") != "STUDIO_RENTAL" and "photographer" not in draft:
            self.show("Выберите фотографа.")
            return
        self.open("booking_time")


class BookingTimeScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Дата", name="booking_time", **kwargs)
        self._free = set()
        self._day = None

    def on_pre_enter(self):
        self.enable_back("booking_place")
        draft = self.crm().draft
        if "studio" not in draft or "service" not in draft:
            self.open("booking_place")
            return
        self._day = None
        start = date.today()
        end = start + timedelta(days=14)
        params = (
            f"service_id={draft['service']['id']}&studio_id={draft['studio']['id']}"
            f"&date_from={start.isoformat()}&date_to={end.isoformat()}"
        )
        if draft.get("photographer"):
            params += f"&photographer_id={draft['photographer']['id']}"
        for addon_id in draft.get("addon_ids") or []:
            params += f"&addon_ids={addon_id}"
        self.work(lambda: self.crm().api.request("GET", f"/bookings/dates?{params}"), self.render)

    def render(self, body_payload):
        self.clear()
        self._free = set(body_payload.get("dates") or [])
        self.list_box.add_widget(Stepper(3 if self._day else 2))
        self.list_box.add_widget(body("Свободное окно", 28, bold=True))
        self.list_box.add_widget(body("Подсвечены дни, где хватает времени на услугу.", 15, MUTED))
        today = date.today()
        start = today - timedelta(days=today.weekday())
        end = today + timedelta(days=13)
        while end.weekday() != 6:
            end += timedelta(days=1)
        cells = []
        cursor = start
        while cursor <= end:
            enabled = cursor.isoformat() in self._free
            cells.append(self._day_cell(cursor, enabled))
            cursor += timedelta(days=1)
        self.list_box.add_widget(grid(cells, 7, 62, spacing=6))
        if not self._free:
            self.list_box.add_widget(body("На ближайшие две недели свободных дней нет.", 14, MUTED))

    def _day_cell(self, day, enabled):
        from app.components.kit import CalendarDay

        return CalendarDay(
            WEEKDAYS[day.weekday()],
            day.day,
            (lambda day=day.isoformat(): self.slots(day)) if enabled else None,
            enabled=enabled,
            selected=day.isoformat() == self._day,
            marked=enabled,
        )

    def slots(self, day):
        self._day = day
        draft = self.crm().draft
        params = f"service_id={draft['service']['id']}&studio_id={draft['studio']['id']}&day={day}"
        if draft.get("photographer"):
            params += f"&photographer_id={draft['photographer']['id']}"
        for addon_id in draft.get("addon_ids") or []:
            params += f"&addon_ids={addon_id}"
        self.work(lambda: self.crm().api.request("GET", f"/bookings/slots?{params}"), lambda payload: self.show_slots(day, payload))

    def show_slots(self, day, payload):
        self.render({"dates": list(self._free)})
        slots = payload.get("slots") or []
        self.list_box.add_widget(body(short_date(day), 18, bold=True))
        if not slots:
            self.list_box.add_widget(body("В этот день свободных интервалов нет.", 14, MUTED))
            return
        buttons = [TimeSlot(time_hm(slot["starts_at"]) or slot["starts_at"][11:16], lambda slot=slot: self.pick(slot)) for slot in slots]
        self.list_box.add_widget(grid(buttons, 3, 46))

    def pick(self, slot):
        self.crm().draft["slot"] = slot
        self.open("booking_confirm")


class BookingConfirmScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Готово", name="booking_confirm", **kwargs)
        self.comment = field("Комментарий к записи")
        self.bonus = field("Списать бонусы", text="0")

    def on_pre_enter(self):
        self.enable_back("booking_time")
        draft = self.crm().draft
        if "slot" not in draft:
            self.open("booking_time")
            return
        self.clear()
        service = draft["service"]
        person = (draft.get("photographer") or {}).get("full_name")
        self.list_box.add_widget(Stepper(4))
        self.list_box.add_widget(body("Проверьте запись", 28, bold=True))
        self.list_box.add_widget(ServiceCard(service["name"], draft["studio"]["name"], money(service["price"])))
        self.list_box.add_widget(info_row("Когда", when_label(draft["slot"]["starts_at"])))
        self.list_box.add_widget(info_row("До", time_hm(draft["slot"].get("ends_at"))))
        if person:
            self.list_box.add_widget(info_row("Фотограф", person))
        self.list_box.add_widget(self.comment)
        self.list_box.add_widget(self.bonus)
        self.list_box.add_widget(PrimaryButton("Забронировать", self.submit, accent=True))

    def submit(self):
        bonus = self.bonus.text.strip() or "0"
        try:
            if Decimal(bonus.replace(",", ".")) < 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            self.show("Введите, сколько бонусов списать, или 0.")
            return
        draft = self.crm().draft
        hold = {"studio_id": draft["studio"]["id"], "service_id": draft["service"]["id"], "starts_at": draft["slot"]["starts_at"]}
        if draft.get("photographer"):
            hold["photographer_id"] = draft["photographer"]["id"]

        def action():
            created = self.crm().api.request("POST", "/bookings/holds", json=hold)
            return self.crm().api.request(
                "POST",
                "/orders/from-hold",
                json={
                    "hold_id": created["id"],
                    "addon_ids": draft.get("addon_ids") or [],
                    "comment": self.comment.text.strip() or None,
                    "bonus_to_spend": bonus.replace(",", "."),
                },
            )

        self.work(action, self.done)

    def done(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "client_orders"
        self.toast("Запись создана")
        self.open("order_detail")


class ClientOrders(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="client_orders", **kwargs)

    def on_pre_enter(self):
        self.set_nav(CLIENT_NAV)
        self.work(lambda: self.crm().api.cached("orders", lambda: self.crm().api.request("GET", "/orders?size=50")), self.render)

    def render(self, page):
        self.clear()
        self.list_box.add_widget(body("Заказы", 32, bold=True))
        self.list_box.add_widget(body("От заявки до выдачи фотографий.", 15, MUTED))
        items = _items(page)
        if not items:
            self.empty("Заказов пока нет", "Первая запись появится здесь сразу после брони.", "Записаться", lambda: self.open("categories"))
            return
        for order in items:
            self.list_box.add_widget(
                OrderCard(
                    order.get("number") or "Заказ",
                    order.get("service_name") or "Съёмка",
                    f"{when_label(order.get('starts_at'))} · {order.get('studio_name') or ''}",
                    money(order.get("total_price")),
                    order.get("status"),
                    lambda order=order: self.open_order(order),
                )
            )

    def open_order(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "client_orders"
        self.open("order_detail")


class ClientPayments(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Оплаты", name="client_payments", **kwargs)

    def on_pre_enter(self):
        self.enable_back("profile")
        self.work(lambda: self.crm().api.request("GET", "/payments"), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Оплаты", 28, bold=True))
        if not rows:
            self.empty("Платежей нет", "Они появятся, когда студия проведёт оплату.", icon="wallet-outline")
            return
        for row in rows:
            from app.theme import PAYMENT_KIND, PAYMENT_METHOD

            kind = PAYMENT_KIND.get(row.get("kind"), row.get("kind"))
            method = PAYMENT_METHOD.get(row.get("method"), row.get("method"))
            self.list_box.add_widget(info_row(f"{row.get('order_number')} · {kind}", money(row.get("amount"))))
            self.list_box.add_widget(line(method or "", 12, MUTED))
