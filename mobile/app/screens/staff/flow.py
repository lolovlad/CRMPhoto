from datetime import date, datetime, time, timedelta, timezone
import calendar
import os
from urllib.parse import quote

from app.components.kit import (
    Avatar,
    BarChart,
    BookingCard,
    Chip,
    ClientCard,
    MetricTile,
    OrderCard,
    PrimaryButton,
    SearchField,
    SecondaryButton,
    ServiceCard,
    StatusBadge,
    ask,
    body,
    gap,
    grid,
    info_row,
    line,
    sheet,
)
from app.components.ui import AppScreen, field
from app.screens.common import PHOTO_NAV, RETOUCH_NAV, STAFF_NAV
from app.theme import (
    MONTHS_NOM,
    MUTED,
    PAYMENT_KIND,
    PAYMENT_METHOD,
    WEEKDAYS,
    as_float,
    full_day,
    greeting,
    money,
    month_title,
    parse_dt,
    role_text,
    short_date,
    time_hm,
    when_label,
)


def _items(page):
    if isinstance(page, dict):
        return page.get("items") or []
    return list(page or [])


def _day_of(value):
    moment = parse_dt(value)
    return moment.date() if moment else None


class StaffHome(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="staff_home", **kwargs)

    def on_pre_enter(self):
        self.set_nav(STAFF_NAV)
        self.work(self.load, self.render)

    def load(self):
        api = self.crm().api
        return {
            "summary": api.request("GET", "/analytics/summary"),
            "orders": api.request("GET", "/orders?size=50"),
            "profile": self.crm().store.session()["profile"],
        }

    def render(self, data):
        self.clear()
        profile = data["profile"] or {}
        summary = data["summary"] or {}
        orders = _items(data["orders"])
        today = date.today()
        today_orders = [order for order in orders if _day_of(order.get("starts_at")) == today and order.get("status") != "CANCELLED"]
        upcoming = []
        for order in orders:
            moment = parse_dt(order.get("starts_at"))
            if moment is None or order.get("status") in {"CANCELLED", "COMPLETED"}:
                continue
            upcoming.append((moment, order))
        upcoming.sort(key=lambda item: item[0])
        self.list_box.add_widget(line(full_day(today), 13, MUTED, medium=True))
        self.list_box.add_widget(body(f"{greeting()}, {profile.get('full_name') or 'коллега'}", 28, bold=True))
        period = ""
        if summary.get("date_from") and summary.get("date_to"):
            period = f"{short_date(summary['date_from'])} — {short_date(summary['date_to'])}"
        self.list_box.add_widget(body(period or "Сводка студии", 14, MUTED))
        self.list_box.add_widget(
            grid(
                [
                    MetricTile("Сегодня", str(len(today_orders))),
                    MetricTile("Прибыль", money(summary.get("profit"))),
                ],
                2,
                92,
            )
        )
        self.list_box.add_widget(body("Ближайшие съёмки", 13, MUTED, medium=True))
        if not upcoming:
            self.list_box.add_widget(body("На ближайшее время съёмок нет.", 14, MUTED))
        for _moment, order in upcoming[:3]:
            self.list_box.add_widget(
                OrderCard(
                    order.get("number") or "Заказ",
                    order.get("client_name") or "Клиент",
                    f"{when_label(order.get('starts_at'))} · {order.get('service_name') or ''}",
                    money(order.get("total_price")),
                    order.get("status"),
                    lambda order=order: self.open_order(order),
                )
            )
        self.list_box.add_widget(body("Быстрые действия", 13, MUTED, medium=True))
        actions = [
            ("Новый заказ", "staff_create"),
            ("Финансы", "staff_finance"),
            ("Аналитика", "staff_analytics"),
            ("Расходы", "staff_expenses"),
            ("Сотрудники", "staff_people"),
            ("Услуги", "staff_services"),
            ("Залы", "staff_studios"),
            ("Организация", "organization"),
        ]
        self.list_box.add_widget(grid([SecondaryButton(label, lambda target=target: self.open(target)) for label, target in actions], 2, 48, spacing=8))

    def open_order(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "staff_home"
        self.open("order_detail")


class StaffOrders(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="staff_orders", **kwargs)

    def on_pre_enter(self):
        self.set_nav(STAFF_NAV)
        self.work(lambda: self.crm().api.request("GET", "/orders?size=50"), self.render)

    def render(self, page):
        self.clear()
        self.list_box.add_widget(body("Заказы", 32, bold=True))
        self.list_box.add_widget(PrimaryButton("Новый заказ", lambda: self.open("staff_create"), accent=True))
        items = _items(page)
        if not items:
            self.empty("Заказов нет", "Создайте первый заказ для клиента студии.", icon="clipboard-text-outline")
            return
        for order in items:
            self.list_box.add_widget(
                OrderCard(
                    order.get("number") or "Заказ",
                    order.get("client_name") or "Клиент",
                    f"{when_label(order.get('starts_at'))} · {order.get('service_name') or ''}",
                    money(order.get("total_price")),
                    order.get("status"),
                    lambda order=order: self.open_order(order),
                )
            )

    def open_order(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "staff_orders"
        self.open("order_detail")


class StaffCreateOrder(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Новый заказ", name="staff_create", **kwargs)
        self.day = field("Дата", text=date.today().isoformat())
        self.clock = field("Время", text="12:00")
        self.comment = field("Комментарий")
        self.query = SearchField("Найти клиента")
        self.query.input.bind(on_text_validate=lambda *_args: self.render())
        self._catalog = {"clients": [], "services": [], "studios": [], "photographers": []}

    def on_pre_enter(self):
        self.enable_back("staff_orders")
        self.work(self.load, self._loaded)

    def load(self):
        api = self.crm().api
        return {
            "clients": api.request("GET", "/clients?size=50")["items"],
            "services": api.request("GET", "/services"),
            "studios": api.request("GET", "/studios"),
            "photographers": api.request("GET", "/bookings/photographers"),
        }

    def _loaded(self, data):
        self._catalog = data
        self.render()

    def _stage(self):
        draft = self.crm().draft
        if "client" not in draft:
            return "client"
        if "service" not in draft:
            return "service"
        if "studio" not in draft:
            return "studio"
        if draft["service"].get("category_code") != "STUDIO_RENTAL" and "photographer" not in draft:
            return "photographer"
        return "when"

    def render(self, *_args):
        self.clear()
        draft = self.crm().draft
        stage = self._stage()
        self.list_box.add_widget(body("Новый заказ", 28, bold=True))
        summary = []
        if draft.get("client"):
            summary.append(draft["client"]["full_name"])
        if draft.get("service"):
            summary.append(draft["service"]["name"])
        if draft.get("studio"):
            summary.append(draft["studio"]["name"])
        if draft.get("photographer"):
            summary.append(draft["photographer"]["full_name"])
        if summary:
            self.list_box.add_widget(body(" · ".join(summary), 14, MUTED))
            self.list_box.add_widget(SecondaryButton("Начать сначала", self.reset))
        if stage == "client":
            self.list_box.add_widget(self.query)
            needle = self.query.text.strip().lower()
            clients = [client for client in self._catalog["clients"] if not needle or needle in (client.get("full_name") or "").lower() or needle in (client.get("phone") or "")]
            if not clients:
                self.list_box.add_widget(body("Клиент не найден.", 14, MUTED))
            for client in clients:
                self.list_box.add_widget(ClientCard(client["full_name"], client.get("phone") or client.get("email") or "", "Выбрать", lambda client=client: self.choose("client", client)))
            return
        if stage == "service":
            for service in self._catalog["services"]:
                self.list_box.add_widget(ServiceCard(service["name"], service.get("category_name") or "", money(service["price"]), lambda service=service: self.choose("service", service)))
            return
        if stage == "studio":
            for studio in self._catalog["studios"]:
                if studio.get("is_blocked"):
                    continue
                self.list_box.add_widget(ServiceCard(studio["name"], studio.get("description") or "Зал", "Выбрать", lambda studio=studio: self.choose("studio", studio)))
            return
        if stage == "photographer":
            for person in self._catalog["photographers"]:
                self.list_box.add_widget(ServiceCard(person["full_name"], "Фотограф", "Выбрать", lambda person=person: self.choose("photographer", person)))
            return
        self.list_box.add_widget(self.day)
        self.list_box.add_widget(self.clock)
        self.list_box.add_widget(self.comment)
        self.list_box.add_widget(PrimaryButton("Создать заказ", self.submit, accent=True))

    def choose(self, key, value):
        self.crm().draft[key] = value
        self.render()

    def reset(self):
        for key in ("client", "service", "studio", "photographer"):
            self.crm().draft.pop(key, None)
        self.render()

    def submit(self):
        draft = self.crm().draft
        try:
            clock = self.clock.text.strip()
            if len(clock) == 5:
                clock += ":00"
            starts = f"{self.day.text.strip()}T{clock}+03:00"
            datetime.fromisoformat(starts)
            payload = {
                "client_id": draft["client"]["id"],
                "service_id": draft["service"]["id"],
                "studio_id": draft["studio"]["id"],
                "photographer_id": None if draft["service"].get("category_code") == "STUDIO_RENTAL" else draft["photographer"]["id"],
                "starts_at": starts,
                "comment": self.comment.text.strip() or None,
                "status": "CONFIRMED",
            }
        except (KeyError, ValueError):
            self.show("Проверьте клиента, услугу, зал, фотографа, дату и время.")
            return
        self.work(lambda: self.crm().api.request("POST", "/orders", json=payload), self.done)

    def done(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "staff_orders"
        self.open("order_detail")


class StaffClients(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="staff_clients", **kwargs)
        self.query = SearchField("Имя, телефон или почта")
        self.query.input.bind(on_text_validate=lambda *_args: self.reload())
        self.archived = False
        self._orders = []

    def on_pre_enter(self):
        self.set_nav(STAFF_NAV)
        self.reload()

    def reload(self):
        text = quote(self.query.text.strip())
        path = "/clients?size=50" + ("&include_archived=true" if self.archived else "") + (f"&q={text}" if text else "")
        self.work(self._load(path), self.render)

    def _load(self, path):
        def action():
            page = self.crm().api.request("GET", path)
            try:
                orders = _items(self.crm().api.request("GET", "/orders?size=100"))
            except Exception:
                orders = []
            return {"page": page, "orders": orders}

        return action

    def render(self, data):
        self.clear()
        self._orders = data["orders"]
        self.list_box.add_widget(body("Клиенты", 32, bold=True))
        self.list_box.add_widget(self.query)
        self.list_box.add_widget(
            grid(
                [
                    PrimaryButton("Найти", self.reload),
                    SecondaryButton("Архив" if not self.archived else "Скрыть архив", self.toggle_archived),
                ],
                2,
                48,
            )
        )
        self.list_box.add_widget(SecondaryButton("Новый клиент", self.create_sheet))
        items = _items(data["page"])
        if not items:
            self.empty("Никого не нашли", "Измените запрос или добавьте клиента.", icon="account-outline")
            return
        stats = {}
        for order in self._orders:
            bucket = stats.setdefault(str(order.get("client_id")), {"count": 0, "last": None})
            bucket["count"] += 1
            moment = parse_dt(order.get("starts_at"))
            if moment and (bucket["last"] is None or moment > bucket["last"]):
                bucket["last"] = moment
        for client in items:
            bucket = stats.get(str(client["id"]), {"count": 0, "last": None})
            meta = f"{bucket['count']} зак."
            if bucket["last"]:
                meta += f" · {short_date(bucket['last'])}"
            if client.get("is_archived"):
                meta += " · архив"
            self.list_box.add_widget(
                ClientCard(client["full_name"], client.get("phone") or client.get("email") or "", meta, lambda client=client: self.open_client(client))
            )

    def toggle_archived(self):
        self.archived = not self.archived
        self.reload()

    def create_sheet(self):
        name = field("ФИО")
        phone = field("Телефон")
        email = field("Почта")

        def save():
            if not name.text.strip() or not (phone.text.strip() or email.text.strip()):
                self.show("Укажите имя и телефон или почту.")
                return
            payload = {"full_name": name.text.strip(), "phone": phone.text.strip() or None, "email": email.text.strip() or None}
            panel.dismiss()
            self.work(lambda: self.crm().api.request("POST", "/clients", json=payload), lambda *_args: self.reload())

        panel = sheet("Новый клиент", [name, phone, email, PrimaryButton("Создать", save)], height=420)

    def open_client(self, client):
        self.crm().draft["client"] = client
        self.open("staff_client")


class StaffClient(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Клиент", name="staff_client", **kwargs)
        self.note = field("Заметка о клиенте")

    def on_pre_enter(self):
        self.enable_back("staff_clients")
        client = self.crm().draft.get("client")
        if not client:
            self.open("staff_clients")
            return
        self.work(lambda: self.crm().api.request("GET", f"/clients/{client['id']}"), self.render)

    def render(self, client):
        self.clear()
        self.crm().draft["client"] = client
        self.list_box.add_widget(Avatar(client["full_name"], 72))
        self.list_box.add_widget(body(client["full_name"], 28, bold=True))
        self.list_box.add_widget(info_row("Телефон", client.get("phone") or "—"))
        self.list_box.add_widget(info_row("Почта", client.get("email") or "—"))
        self.list_box.add_widget(info_row("С нами", short_date(client.get("registered_at"))))
        self.list_box.add_widget(body(client.get("preferences") or "Пожелания не указаны", 15, MUTED))
        self.list_box.add_widget(self.note)
        self.list_box.add_widget(PrimaryButton("Сохранить заметку", lambda: self.interact(client)))
        archived = client.get("is_archived")
        label = "Вернуть из архива" if archived else "В архив"
        action = "restore" if archived else "archive"
        self.list_box.add_widget(
            SecondaryButton(
                label,
                lambda: ask("Изменить архив?", "Карточка останется в базе студии.", label, lambda: self.archive(client, action), danger=not archived),
            )
        )

    def interact(self, client):
        note = self.note.text.strip()
        if not note:
            self.show("Напишите текст заметки.")
            return
        payload = {"type": "NOTE", "note": note}
        self.work(lambda: self.crm().api.request("POST", f"/clients/{client['id']}/interactions", json=payload), lambda *_args: self.toast("Заметка сохранена"))

    def archive(self, client, action):
        self.work(lambda: self.crm().api.request("POST", f"/clients/{client['id']}/{action}"), lambda *_args: self.on_pre_enter())


class StaffMore(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Разделы", name="staff_more", **kwargs)

    def on_pre_enter(self):
        self.set_nav(STAFF_NAV)
        self.clear()
        self.list_box.add_widget(body("Разделы студии", 28, bold=True))
        for label, target in (
            ("Календарь", "staff_schedule"),
            ("Финансы", "staff_finance"),
            ("Расходы", "staff_expenses"),
            ("Аналитика", "staff_analytics"),
            ("Сотрудники", "staff_people"),
            ("Услуги", "staff_services"),
            ("Залы", "staff_studios"),
            ("Галереи", "client_galleries"),
            ("Организация", "organization"),
            ("Уведомления", "notifications"),
        ):
            self.list_box.add_widget(SecondaryButton(label, lambda target=target: self.open(target)))


class StaffSchedule(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="staff_schedule", **kwargs)
        self.mode = "week"
        self.cursor = date.today()
        self.studio = None
        self._bundle = {"studios": [], "orders": []}
        self._holds = []

    def on_pre_enter(self):
        self.set_nav(STAFF_NAV)
        self.work(self.load, self._loaded)

    def load(self):
        api = self.crm().api
        return {"studios": api.request("GET", "/studios"), "orders": _items(api.request("GET", "/orders?size=100"))}

    def _loaded(self, data):
        self._bundle = data
        self._refresh_holds()

    def _range(self):
        if self.mode == "day":
            return self.cursor, self.cursor
        if self.mode == "week":
            start = self.cursor - timedelta(days=self.cursor.weekday())
            return start, start + timedelta(days=6)
        start = self.cursor.replace(day=1)
        if start.month == 12:
            end = date(start.year + 1, 1, 1) - timedelta(days=1)
        else:
            end = date(start.year, start.month + 1, 1) - timedelta(days=1)
        return start, end

    def _refresh_holds(self):
        studio = self.studio
        if not studio:
            self._holds = []
            self.render()
            return
        start, end = self._range()
        zone = timezone(timedelta(hours=3))
        start_at = quote(datetime.combine(start, time.min, tzinfo=zone).isoformat())
        end_at = quote(datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone).isoformat())
        self.work(
            lambda: self.crm().api.request("GET", f"/studios/{studio['id']}/schedule?start={start_at}&end={end_at}"),
            self._holds_ready,
        )

    def _holds_ready(self, rows):
        self._holds = rows or []
        self.render()

    def render(self, *_args):
        self.clear()
        start, end = self._range()
        title = full_day(self.cursor) if self.mode == "day" else month_title(self.cursor)
        self.list_box.add_widget(body("Календарь", 32, bold=True))
        self.list_box.add_widget(body(title, 16, MUTED))
        self.list_box.add_widget(
            grid(
                [
                    Chip("День", lambda: self.set_mode("day"), selected=self.mode == "day"),
                    Chip("Неделя", lambda: self.set_mode("week"), selected=self.mode == "week"),
                    Chip("Месяц", lambda: self.set_mode("month"), selected=self.mode == "month"),
                ],
                3,
                40,
            )
        )
        self.list_box.add_widget(
            grid(
                [
                    SecondaryButton("Раньше", lambda: self.shift(-1)),
                    SecondaryButton("Дальше", lambda: self.shift(1)),
                ],
                2,
                44,
            )
        )
        studios = [Chip("Все залы", lambda: self.pick_studio(None), selected=self.studio is None)]
        for studio in self._bundle["studios"]:
            studios.append(Chip(studio["name"], lambda studio=studio: self.pick_studio(studio), selected=(self.studio or {}).get("id") == studio["id"]))
        self.list_box.add_widget(grid(studios, 2, 40))
        if self.mode == "month":
            weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(self.cursor.year, self.cursor.month)
            cells = []
            for week in weeks:
                for day in week:
                    in_month = day.month == self.cursor.month
                    cells.append(self._cell(day, in_month))
            self.list_box.add_widget(grid(cells, 7, 62, spacing=6))
        elif self.mode == "week":
            cells = []
            day = start
            while day <= end:
                cells.append(self._cell(day, True))
                day += timedelta(days=1)
            self.list_box.add_widget(grid(cells, 7, 62, spacing=6))
        self._day_list()

    def _events_on(self, day):
        studio_id = (self.studio or {}).get("id")
        rows = []
        for order in self._bundle["orders"]:
            if _day_of(order.get("starts_at")) != day:
                continue
            if studio_id and str(order.get("studio_id")) != str(studio_id):
                continue
            rows.append(order)
        return rows

    def _cell(self, day, enabled):
        from app.components.kit import CalendarDay

        return CalendarDay(
            WEEKDAYS[day.weekday()],
            day.day,
            lambda day=day: self.focus(day),
            enabled=enabled,
            selected=day == self.cursor,
            marked=bool(self._events_on(day)) or any(_day_of(item.get("starts_at")) == day for item in self._holds),
        )

    def _day_list(self):
        self.list_box.add_widget(body(full_day(self.cursor), 18, bold=True))
        orders = self._events_on(self.cursor)
        known = {str(order.get("starts_at")) for order in orders}
        if not orders and not self._holds:
            self.list_box.add_widget(body("В этот день записей нет.", 14, MUTED))
            return
        for order in orders:
            moment = parse_dt(order.get("starts_at"))
            self.list_box.add_widget(
                BookingCard(
                    moment.day if moment else "—",
                    time_hm(order.get("starts_at")),
                    order.get("client_name") or "Клиент",
                    f"{order.get('service_name') or ''} · {order.get('studio_name') or ''}",
                    order.get("status"),
                    lambda order=order: self.open_order(order),
                )
            )
        for hold in self._holds:
            if _day_of(hold.get("starts_at")) != self.cursor:
                continue
            if str(hold.get("starts_at")) in known:
                continue
            self.list_box.add_widget(info_row(time_hm(hold.get("starts_at")), "Удержание слота"))
            self.list_box.add_widget(StatusBadge(hold.get("status") or "HOLD"))

    def set_mode(self, mode):
        self.mode = mode
        self._refresh_holds()

    def shift(self, direction):
        if self.mode == "month":
            month = self.cursor.month + direction
            year = self.cursor.year
            while month < 1:
                month += 12
                year -= 1
            while month > 12:
                month -= 12
                year += 1
            last = calendar.monthrange(year, month)[1]
            self.cursor = date(year, month, min(self.cursor.day, last))
        elif self.mode == "week":
            self.cursor += timedelta(days=7 * direction)
        else:
            self.cursor += timedelta(days=direction)
        self._refresh_holds()

    def focus(self, day):
        self.cursor = day
        self.render()

    def pick_studio(self, studio):
        self.studio = studio
        self._refresh_holds()

    def open_order(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "staff_schedule"
        self.open("order_detail")


class StaffFinance(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Финансы", name="staff_finance", **kwargs)

    def on_pre_enter(self):
        self.enable_back("staff_home")
        self.work(lambda: self.crm().api.request("GET", "/payments"), self.render)

    def render(self, rows):
        self.clear()
        rows = rows or []
        incoming = sum(as_float(row.get("amount")) for row in rows if row.get("kind") != "REFUND")
        refunds = sum(as_float(row.get("amount")) for row in rows if row.get("kind") == "REFUND")
        self.list_box.add_widget(body("Финансы", 28, bold=True))
        self.list_box.add_widget(grid([MetricTile("Поступления", money(incoming)), MetricTile("Возвраты", money(refunds))], 2, 92))
        if not rows:
            self.empty("Платежей нет", "Оплаты по заказам появятся в этом списке.", icon="wallet-outline")
            return
        for row in rows:
            kind = PAYMENT_KIND.get(row.get("kind"), row.get("kind"))
            method = PAYMENT_METHOD.get(row.get("method"), row.get("method"))
            self.list_box.add_widget(info_row(f"{row.get('order_number')} · {kind}", money(row.get("amount"))))
            self.list_box.add_widget(line(method or "", 12, MUTED))


class StaffExpenses(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Расходы", name="staff_expenses", **kwargs)
        self.category = field("Категория")
        self.amount = field("Сумма")
        self.description = field("Описание")
        self.day = field("Дата", text=date.today().isoformat())

    def on_pre_enter(self):
        self.enable_back("staff_home")
        self.work(lambda: self.crm().api.request("GET", "/expenses"), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Расходы", 28, bold=True))
        for widget in (self.category, self.amount, self.description, self.day):
            self.list_box.add_widget(widget)
        self.list_box.add_widget(PrimaryButton("Добавить расход", self.create))
        if not rows:
            self.list_box.add_widget(body("Расходов пока нет.", 14, MUTED))
            return
        for row in rows:
            self.list_box.add_widget(info_row(row.get("category") or "Расход", money(row.get("amount"))))
            self.list_box.add_widget(line(row.get("description") or short_date(row.get("occurred_on")), 13, MUTED))

    def create(self):
        from decimal import Decimal, InvalidOperation

        try:
            if Decimal(self.amount.text.strip().replace(",", ".")) <= 0:
                raise InvalidOperation
            date.fromisoformat(self.day.text.strip())
        except (InvalidOperation, ValueError):
            self.show("Укажите сумму и дату в формате ГГГГ-ММ-ДД.")
            return
        if not self.category.text.strip() or not self.description.text.strip():
            self.show("Нужны категория и описание.")
            return
        payload = {
            "category": self.category.text.strip(),
            "amount": self.amount.text.strip().replace(",", "."),
            "description": self.description.text.strip(),
            "occurred_on": self.day.text.strip(),
        }
        self.work(lambda: self.crm().api.request("POST", "/expenses", json=payload), lambda *_args: self.on_pre_enter())


class StaffAnalytics(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Аналитика", name="staff_analytics", **kwargs)

    def on_pre_enter(self):
        self.enable_back("staff_home")
        api = self.crm().api
        self.work(
            lambda: {
                "summary": api.request("GET", "/analytics/summary"),
                "services": api.request("GET", "/analytics/services"),
                "months": api.request("GET", "/analytics/revenue-by-month"),
            },
            self.render,
        )

    def render(self, data):
        self.clear()
        summary = data["summary"] or {}
        self.list_box.add_widget(body("Аналитика", 28, bold=True))
        if summary.get("date_from"):
            self.list_box.add_widget(body(f"{short_date(summary['date_from'])} — {short_date(summary['date_to'])}", 14, MUTED))
        self.list_box.add_widget(
            grid(
                [
                    MetricTile("Выручка", money(summary.get("booked_revenue"))),
                    MetricTile("Оплачено", money(summary.get("payments_received"))),
                    MetricTile("Расходы", money(summary.get("expenses"))),
                    MetricTile("Прибыль", money(summary.get("profit"))),
                ],
                2,
                92,
            )
        )
        self.list_box.add_widget(info_row("Заказы", str(summary.get("order_count") or 0)))
        self.list_box.add_widget(info_row("Средний чек", money(summary.get("average_check"))))
        self.list_box.add_widget(info_row("Новые клиенты", str(summary.get("new_clients") or 0)))
        self.list_box.add_widget(info_row("Повторные", str(summary.get("repeat_clients") or 0)))
        self.list_box.add_widget(body("Популярные услуги", 13, MUTED, medium=True))
        self.list_box.add_widget(
            BarChart([(row["service_name"], as_float(row["revenue"])) for row in data["services"] or []])
        )
        self.list_box.add_widget(body("Оплаты по месяцам", 13, MUTED, medium=True))
        months = []
        for row in data["months"] or []:
            months.append((f"{MONTHS_NOM[int(row['month']) - 1][:3]} {int(row['year'])}", as_float(row["payments_received"])))
        self.list_box.add_widget(BarChart(months))


class StaffPeople(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Сотрудники", name="staff_people", **kwargs)

    def on_pre_enter(self):
        self.enable_back("staff_home")
        self.work(lambda: self.crm().api.request("GET", "/employees"), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Команда", 28, bold=True))
        if not rows:
            self.empty("Сотрудников нет", "Они появятся, когда будут добавлены в студию.", icon="account-group-outline")
            return
        for row in rows:
            self.list_box.add_widget(
                ClientCard(row["full_name"], row.get("position") or "", role_text(row.get("roles")), lambda row=row: self.stats(row))
            )

    def stats(self, row):
        self.work(lambda: self.crm().api.request("GET", f"/employees/{row['id']}/stats"), lambda body_payload: self.show_stats(row, body_payload))

    def show_stats(self, row, payload):
        self.clear()
        self.list_box.add_widget(Avatar(row["full_name"], 64))
        self.list_box.add_widget(body(row["full_name"], 28, bold=True))
        self.list_box.add_widget(body(row.get("position") or "", 15, MUTED))
        labels = (
            ("assigned_orders", "Назначено"),
            ("upcoming_orders", "Впереди"),
            ("completed_orders", "Завершено"),
            ("cancelled_orders", "Отмены"),
        )
        tiles = [MetricTile(label, str(payload.get(key) or 0)) for key, label in labels]
        self.list_box.add_widget(grid(tiles, 2, 92))
        self.list_box.add_widget(SecondaryButton("К списку", self.on_pre_enter))


class StaffServices(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Услуги", name="staff_services", **kwargs)

    def on_pre_enter(self):
        self.enable_back("staff_home")
        self.work(lambda: self.crm().api.request("GET", "/services"), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Услуги", 28, bold=True))
        if not rows:
            self.empty("Прайс пуст", "Опубликованных услуг пока нет.", icon="camera-outline")
            return
        for row in rows:
            state = "В прайсе" if row.get("is_active") else "Скрыта"
            self.list_box.add_widget(ServiceCard(row["name"], f"{row.get('category_name') or ''} · {state}", f"{money(row['price'])} · {row['duration_minutes']} мин"))


class StaffStudios(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Залы", name="staff_studios", **kwargs)
        self.zone_name = field("Название фотозоны")

    def on_pre_enter(self):
        self.enable_back("staff_home")
        self.work(lambda: self.crm().api.request("GET", "/studios"), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Залы", 28, bold=True))
        self.list_box.add_widget(self.zone_name)
        if not rows:
            self.empty("Помещений нет", "Добавьте зал в студии.", icon="storefront-outline")
            return
        for row in rows:
            zones = ", ".join(zone["name"] for zone in row.get("zones") or []) or "Зон пока нет"
            blocked = "Закрыт" if row.get("is_blocked") else "Открыт"
            self.list_box.add_widget(ServiceCard(row["name"], zones, blocked))
            self.list_box.add_widget(SecondaryButton("Добавить зону", lambda row=row: self.zone(row)))
            label = "Открыть зал" if row.get("is_blocked") else "Закрыть зал"
            action = "unblock" if row.get("is_blocked") else "block"
            self.list_box.add_widget(
                SecondaryButton(
                    label,
                    lambda row=row, action=action, label=label: ask(
                        "Изменить доступность зала?",
                        row["name"],
                        label,
                        lambda row=row, action=action: self.block(row, action),
                    ),
                )
            )

    def zone(self, studio):
        name = self.zone_name.text.strip()
        if not name:
            self.show("Введите название зоны.")
            return
        self.work(lambda: self.crm().api.request("POST", f"/studios/{studio['id']}/zones", json={"name": name}), lambda *_args: self.on_pre_enter())

    def block(self, studio, action):
        self.work(lambda: self.crm().api.request("POST", f"/studios/{studio['id']}/{action}"), lambda *_args: self.on_pre_enter())


class OrganizationScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Организация", name="organization", **kwargs)
        self.phone = field("Телефон")
        self.address = field("Адрес")

    def on_pre_enter(self):
        self.enable_back("staff_home")
        self.work(lambda: self.crm().api.request("GET", "/organization"), self.render)

    def render(self, org):
        self.clear()
        self.list_box.add_widget(body(org.get("name") or "Студия", 28, bold=True))
        self.list_box.add_widget(body(org.get("description") or "Контакты, которые видят клиенты.", 15, MUTED))
        self.phone.text = org.get("phone") or ""
        self.address.text = org.get("address") or ""
        self.list_box.add_widget(self.phone)
        self.list_box.add_widget(self.address)
        self.list_box.add_widget(PrimaryButton("Сохранить", lambda: self.save(org)))

    def save(self, org):
        payload = {"phone": self.phone.text.strip() or None, "address": self.address.text.strip() or None}
        self.work(lambda: self.crm().api.request("PATCH", "/organization", json=payload), self.render)


class PhotoHome(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="photo_home", **kwargs)

    def on_pre_enter(self):
        self.set_nav(PHOTO_NAV)
        self.work(lambda: self.crm().api.request("GET", "/orders?size=50"), self.render)

    def render(self, page):
        self.clear()
        profile = self.crm().store.session()["profile"]
        orders = _items(page)
        today = [order for order in orders if _day_of(order.get("starts_at")) == date.today() and order.get("status") != "CANCELLED"]
        self.list_box.add_widget(line(full_day(date.today()), 13, MUTED, medium=True))
        self.list_box.add_widget(body(f"{greeting()}, {profile.get('full_name') or 'фотограф'}", 28, bold=True))
        self.list_box.add_widget(MetricTile("Съёмки сегодня", str(len(today))))
        if not orders:
            self.empty("Съёмок нет", "Когда вас назначат на заказ, он появится здесь.", icon="camera-outline")
            return
        for order in orders:
            self.list_box.add_widget(
                OrderCard(
                    order.get("number") or "Съёмка",
                    order.get("client_name") or "Клиент",
                    f"{when_label(order.get('starts_at'))} · {order.get('studio_name') or ''}",
                    order.get("service_name") or "",
                    order.get("status"),
                    lambda order=order: self.open_order(order),
                )
            )

    def open_order(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "photo_home"
        self.crm().draft["upload_kind"] = "ORIGINAL"
        self.open("order_detail")


class PhotoSchedule(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="photo_schedule", **kwargs)

    def on_pre_enter(self):
        self.set_nav(PHOTO_NAV)
        profile = self.crm().store.session()["profile"]
        employee_id = profile.get("employee_id")
        if not employee_id:
            self.clear()
            self.list_box.add_widget(body("Расписание", 28, bold=True))
            self.empty("Профиль сотрудника не найден", "В учётной записи нет карточки фотографа.", icon="calendar-blank-outline")
            return
        self.work(lambda: self.crm().api.request("GET", f"/employees/{employee_id}/orders"), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Моё расписание", 28, bold=True))
        if not rows:
            self.empty("Заказов нет", "Свободные дни можно не отмечать — список сам останется пустым.", icon="calendar-outline")
            return
        grouped = {}
        for order in rows:
            day = _day_of(order.get("starts_at")) or date.min
            grouped.setdefault(day, []).append(order)
        for day in sorted(grouped):
            self.list_box.add_widget(body(full_day(day) if day != date.min else "Без даты", 16, bold=True))
            for order in grouped[day]:
                moment = parse_dt(order.get("starts_at"))
                self.list_box.add_widget(
                    BookingCard(
                        moment.day if moment else "—",
                        time_hm(order.get("starts_at")),
                        order.get("client_name") or order.get("service_name") or "Съёмка",
                        order.get("studio_name") or order.get("status") or "",
                        order.get("status") or "CONFIRMED",
                    )
                )


class UploadScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Загрузка", name="upload", **kwargs)
        self.path = field("Путь к JPEG, PNG или WEBP")
        self.kind_value = "ORIGINAL"

    def on_pre_enter(self):
        self.enable_back("order_detail")
        self.kind_value = self.crm().draft.get("upload_kind") or "ORIGINAL"
        self.clear()
        self.list_box.add_widget(body("Кадр в альбом", 28, bold=True))
        self.list_box.add_widget(body("Файл уйдёт в галерею текущего заказа.", 15, MUTED))
        self.list_box.add_widget(self.path)
        self.list_box.add_widget(
            grid(
                [
                    Chip("Оригинал", lambda: self.kind("ORIGINAL"), selected=self.kind_value == "ORIGINAL"),
                    Chip("Обработка", lambda: self.kind("RETOUCHED"), selected=self.kind_value == "RETOUCHED"),
                ],
                2,
                40,
            )
        )
        self.list_box.add_widget(PrimaryButton("Загрузить", self.submit))

    def kind(self, value):
        self.kind_value = value
        self.crm().draft["upload_kind"] = value
        self.on_pre_enter()

    def submit(self):
        path = self.path.text.strip().strip('"')
        kind = self.kind_value or "ORIGINAL"
        if kind not in {"ORIGINAL", "RETOUCHED"}:
            self.show("Выберите оригинал или обработку.")
            return
        if not path or not os.path.isfile(path):
            self.show("Файл не найден. Укажите полный путь.")
            return
        order_id = self.crm().draft.get("order_id")
        if not order_id:
            self.show("Сначала откройте заказ.")
            return

        def action():
            galleries = self.crm().api.request("GET", f"/galleries?order_id={order_id}")
            if galleries:
                gallery_id = galleries[0]["id"]
            else:
                created = self.crm().api.request("POST", "/galleries", json={"order_id": order_id, "title": "Материалы"})
                gallery_id = created["id"]
            with open(path, "rb") as handle:
                data = handle.read()
            filename = path.replace("\\", "/").rsplit("/", 1)[-1]
            ext = filename.lower().rsplit(".", 1)[-1]
            content_type = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(ext, "application/octet-stream")
            return self.crm().api.request(
                "POST",
                f"/galleries/{gallery_id}/photos",
                data={"kind": kind},
                files={"file": (filename, data, content_type)},
            )

        self.work(action, lambda *_args: self.open("order_detail"))


class AssignRetouch(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Ретушёр", name="assign_retouch", **kwargs)

    def on_pre_enter(self):
        self.enable_back("order_detail")
        self.work(lambda: self.crm().api.request("GET", "/employees?role=RETOUCHER"), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Кому отдать обработку", 28, bold=True))
        people = [row for row in rows or [] if "RETOUCHER" in (row.get("roles") or [])]
        if not people:
            self.empty("Ретушёров нет", "В студии пока некому назначить задачу.", icon="brush")
            return
        for person in people:
            self.list_box.add_widget(ClientCard(person["full_name"], person.get("position") or "Ретушёр", "Назначить", lambda person=person: self.assign(person)))

    def assign(self, person):
        payload = {"order_id": self.crm().draft["order_id"], "assignee_id": person["id"]}
        self.work(lambda: self.crm().api.request("POST", "/retouch", json=payload), lambda *_args: self.open("order_detail"))


class RetouchHome(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="retouch_home", **kwargs)

    def on_pre_enter(self):
        self.set_nav(RETOUCH_NAV)
        self.work(lambda: self.crm().api.request("GET", "/retouch"), self.render)

    def render(self, rows):
        self.clear()
        profile = self.crm().store.session()["profile"]
        self.list_box.add_widget(body(f"{greeting()}, {profile.get('full_name') or 'ретушёр'}", 28, bold=True))
        self.list_box.add_widget(body("Задачи обработки по заказам студии.", 15, MUTED))
        if not rows:
            self.empty("Задач нет", "Когда фотограф передаст съёмку, карточка появится здесь.", icon="brush")
            return
        for task in rows:
            due = when_label(task.get("due_at")) if task.get("due_at") else "Срок не задан"
            self.list_box.add_widget(
                OrderCard(
                    task.get("order_number") or "Задача",
                    task.get("assignee_name") or "Исполнитель",
                    due,
                    task.get("comment") or "Без комментария",
                    task.get("status"),
                    lambda task=task: self.open_task(task),
                )
            )

    def open_task(self, task):
        self.crm().draft["task"] = task
        self.crm().draft["order_id"] = task["order_id"]
        self.crm().draft["return_to"] = "retouch_home"
        self.open("retouch_task")


class RetouchTask(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Задача", name="retouch_task", **kwargs)

    def on_pre_enter(self):
        self.enable_back("retouch_home")
        task = self.crm().draft.get("task")
        if not task:
            self.open("retouch_home")
            return
        self.work(lambda: self.crm().api.request("GET", f"/retouch/{task['id']}"), self.render)

    def render(self, task):
        self.clear()
        self.crm().draft["task"] = task
        self.list_box.add_widget(line(task.get("order_number") or "Задача", 13, MUTED, medium=True))
        self.list_box.add_widget(body(task.get("assignee_name") or "Обработка", 28, bold=True))
        self.list_box.add_widget(StatusBadge(task.get("status")))
        if task.get("due_at"):
            self.list_box.add_widget(info_row("Срок", when_label(task.get("due_at"))))
        if task.get("comment"):
            self.list_box.add_widget(body(task["comment"], 15, MUTED))
        labels = (("IN_PROGRESS", "В работу"), ("REVIEW", "На проверку"), ("READY", "Готово"))
        for status, label in labels:
            widget = PrimaryButton(label, lambda status=status: self.move(task, status)) if status == "READY" else SecondaryButton(label, lambda status=status: self.move(task, status))
            self.list_box.add_widget(widget)
        history = task.get("history") or []
        if history:
            self.list_box.add_widget(body("История", 13, MUTED, medium=True))
            for item in history[-6:]:
                self.list_box.add_widget(body(f"{item.get('from_status') or '—'} → {item.get('to_status')}", 14))
        self.list_box.add_widget(SecondaryButton("Исходники", self.sources))
        self.list_box.add_widget(SecondaryButton("Загрузить обработанное", self.upload))

    def move(self, task, status):
        self.work(lambda: self.crm().api.request("POST", f"/retouch/{task['id']}/transition", json={"status": status}), self.render)

    def sources(self):
        self.crm().draft["return_to"] = "retouch_task"
        self.open("client_galleries")

    def upload(self):
        self.crm().draft["upload_kind"] = "RETOUCHED"
        self.open("upload")
