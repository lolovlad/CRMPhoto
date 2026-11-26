from datetime import date, timedelta
import webbrowser

from app.components.kit import (
    Avatar,
    BarChart,
    GhostButton,
    Hairline,
    Hero,
    MetricTile,
    PhotoGrid,
    PhotoTile,
    Pipeline,
    PrimaryButton,
    SecondaryButton,
    Stars,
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
from app.theme import (
    CLIENT_CANCEL,
    INK,
    MUTED,
    PAYMENT_KIND,
    PAYMENT_METHOD,
    PHOTO_KIND,
    money,
    role_text,
    short_date,
    status_label,
    when_label,
)


CLIENT_NAV = [
    ("Главная", "client_home", "home-outline"),
    ("Записи", "client_bookings", "calendar-outline"),
    ("Заказы", "client_orders", "clipboard-text-outline"),
    ("Галерея", "client_galleries", "image-outline"),
    ("Профиль", "profile", "account-outline"),
]
STAFF_NAV = [
    ("Обзор", "staff_home", "view-dashboard-outline"),
    ("Календарь", "staff_schedule", "calendar-month-outline"),
    ("Заказы", "staff_orders", "clipboard-text-outline"),
    ("Клиенты", "staff_clients", "account-group-outline"),
    ("Профиль", "profile", "account-outline"),
]
PHOTO_NAV = [
    ("Съёмки", "photo_home", "camera-outline"),
    ("Календарь", "photo_schedule", "calendar-outline"),
    ("Профиль", "profile", "account-outline"),
]
RETOUCH_NAV = [
    ("Задачи", "retouch_home", "brush"),
    ("Профиль", "profile", "account-outline"),
]

ADMIN_MOVES = (
    ("CONFIRMED", "Подтвердить"),
    ("SHOOTING_COMPLETED", "Съёмка завершена"),
    ("PROCESSING", "В обработку"),
    ("READY", "Готово к выдаче"),
    ("COMPLETED", "Выдать клиенту"),
    ("CANCELLED", "Отменить заказ"),
)
ORDER_NEXT = {
    "NEW": {"PENDING_CONFIRMATION", "CONFIRMED", "CANCELLED"},
    "PENDING_CONFIRMATION": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"SHOOTING_COMPLETED", "CANCELLED"},
    "SHOOTING_COMPLETED": {"PROCESSING", "CANCELLED"},
    "PROCESSING": {"READY", "CANCELLED"},
    "READY": {"COMPLETED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


def nav_for(roles: list[str]):
    roles = set(roles or [])
    if "OWNER" in roles or "ADMIN" in roles:
        return STAFF_NAV
    if "PHOTOGRAPHER" in roles:
        return PHOTO_NAV
    if "RETOUCHER" in roles:
        return RETOUCH_NAV
    return CLIENT_NAV


def _return_to(screen) -> str:
    draft = screen.crm().draft
    return draft.get("return_to") or screen.crm().route(screen.crm().store.session()["profile"])


class ProfileScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="profile", **kwargs)

    def on_pre_enter(self):
        profile = self.crm().store.session()["profile"]
        self.set_nav(nav_for(profile.get("roles")))
        self.work(lambda: self.crm().api.request("GET", "/users/me"), self.render)

    def render(self, profile):
        self.clear()
        roles = profile.get("roles") or []
        self.list_box.add_widget(Avatar(profile.get("full_name") or "Профиль", 72))
        self.list_box.add_widget(body(profile.get("full_name") or "Профиль", 28, bold=True))
        self.list_box.add_widget(body(profile.get("email") or profile.get("phone") or "", 15, MUTED))
        self.list_box.add_widget(line(role_text(roles), 13, MUTED, medium=True))
        self.list_box.add_widget(gap(6))
        if "CLIENT" in roles and not ({"OWNER", "ADMIN", "PHOTOGRAPHER", "RETOUCHER"} & set(roles)):
            self.list_box.add_widget(SecondaryButton("Бонусы", lambda: self.open("loyalty")))
            self.list_box.add_widget(SecondaryButton("Оплаты", lambda: self.open("client_payments")))
        if "OWNER" in roles or "ADMIN" in roles:
            self.list_box.add_widget(body("Студия", 13, MUTED, medium=True))
            for label, target in (
                ("Финансы", "staff_finance"),
                ("Расходы", "staff_expenses"),
                ("Аналитика", "staff_analytics"),
                ("Сотрудники", "staff_people"),
                ("Услуги", "staff_services"),
                ("Залы", "staff_studios"),
                ("Организация", "organization"),
            ):
                self.list_box.add_widget(SecondaryButton(label, lambda target=target: self.open(target)))
        self.list_box.add_widget(SecondaryButton("Уведомления", lambda: self.open("notifications")))
        self.list_box.add_widget(SecondaryButton("Настройки", lambda: self.open("settings")))
        self.list_box.add_widget(GhostButton("Выйти", lambda: ask("Выйти из аккаунта?", "Сессия на этом устройстве будет закрыта.", "Выйти", self.logout, danger=True)))

    def logout(self):
        self.work(lambda: self.crm().api.logout(), lambda *_args: self.open("login"))


class SettingsScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Настройки", name="settings", **kwargs)
        self.address = field("Адрес API")

    def on_pre_enter(self):
        self.enable_back("profile")
        self.clear()
        self.list_box.add_widget(body("Сервер", 28, bold=True))
        self.list_box.add_widget(body("На компьютере оставьте localhost. На телефоне укажите IP этого компьютера в сети.", 15, MUTED))
        self.address.text = self.crm().api.base
        self.list_box.add_widget(self.address)
        self.list_box.add_widget(PrimaryButton("Сохранить", self.save))

    def save(self):
        from app.core.config import rejects_localhost

        url = self.address.text.strip().rstrip("/")
        problem = rejects_localhost(url, self.crm().android)
        if problem:
            self.show(problem)
            return
        if not url.startswith("http"):
            self.show("Адрес должен начинаться с http:// или https://")
            return
        self.crm().api.set_base(url)
        self.toast("Адрес сохранён. Если сервер другой, войдите снова.")


class NotificationsScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Уведомления", name="notifications", **kwargs)

    def on_pre_enter(self):
        self.enable_back("profile")
        self.work(lambda: self.crm().api.cached("notifications", lambda: self.crm().api.request("GET", "/notifications")), self.render)

    def render(self, rows):
        self.clear()
        self.list_box.add_widget(body("Что происходит", 28, bold=True))
        self.list_box.add_widget(GhostButton("Отметить все прочитанными", self.read_all))
        if not rows:
            self.empty("Тишина", "Новых уведомлений нет.", icon="bell-outline")
            return
        for row in rows:
            title = row.get("title") or "Уведомление"
            prefix = "" if row.get("is_read") else "Новое · "
            self.list_box.add_widget(
                SecondaryButton(prefix + title, lambda row=row: self.read(row))
            )
            self.list_box.add_widget(body(row.get("body") or "", 14, MUTED))

    def read(self, row):
        self.work(lambda: self.crm().api.request("POST", f"/notifications/{row['id']}/read"), lambda *_args: self.on_pre_enter())

    def read_all(self):
        self.work(lambda: self.crm().api.request("POST", "/notifications/read-all"), lambda *_args: self.on_pre_enter())


class OrderDetailScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Заказ", name="order_detail", **kwargs)
        self.amount = field("Сумма оплаты")

    def on_pre_enter(self):
        self.enable_back(lambda: self.open(_return_to(self)))
        order_id = self.crm().draft.get("order_id")
        if not order_id:
            self.open(_return_to(self))
            return
        self.work(lambda: self.crm().api.request("GET", f"/orders/{order_id}"), self.render)

    def render(self, order):
        self.clear()
        roles = set(self.crm().store.session()["profile"].get("roles") or [])
        self.list_box.add_widget(line(order["number"], 13, MUTED, medium=True))
        self.list_box.add_widget(body(order["service_name"], 28, bold=True))
        self.list_box.add_widget(StatusBadge(order["status"]))
        self.list_box.add_widget(Pipeline(order["status"]))
        self.list_box.add_widget(info_row("Когда", when_label(order.get("starts_at"))))
        self.list_box.add_widget(info_row("Зал", order.get("studio_name")))
        self.list_box.add_widget(info_row("Клиент", order.get("client_name")))
        if order.get("photographer_name"):
            self.list_box.add_widget(info_row("Фотограф", order["photographer_name"]))
        self.list_box.add_widget(gap(4))
        self.list_box.add_widget(
            grid(
                [
                    MetricTile("Стоимость", money(order.get("total_price"))),
                    MetricTile("Долг", money(order.get("debt"))),
                ],
                2,
                92,
            )
        )
        if order.get("client_preferences"):
            self.list_box.add_widget(body("Пожелания", 13, MUTED, medium=True))
            self.list_box.add_widget(body(order["client_preferences"], 15))
        if order.get("comment"):
            self.list_box.add_widget(body(order["comment"], 15, MUTED))
        payments = order.get("payments") or []
        if payments:
            self.list_box.add_widget(body("Платежи", 13, MUTED, medium=True))
            for item in payments:
                kind = PAYMENT_KIND.get(item["kind"], item["kind"])
                method = PAYMENT_METHOD.get(item["method"], item["method"])
                self.list_box.add_widget(info_row(f"{kind} · {method}", money(item["amount"])))
        history = order.get("history") or []
        if history:
            self.list_box.add_widget(Hairline())
            self.list_box.add_widget(body("Ход заказа", 13, MUTED, medium=True))
            for item in history[-6:]:
                self.list_box.add_widget(
                    body(f"{status_label(item.get('from_status'))} → {status_label(item.get('to_status'))}", 14)
                )
                self.list_box.add_widget(line(when_label(item.get("created_at")), 12, MUTED))
        allowed = ORDER_NEXT.get(order["status"], set())
        if "CLIENT" in roles and order["status"] in CLIENT_CANCEL and "CANCELLED" in allowed:
            self.list_box.add_widget(
                SecondaryButton(
                    "Отменить запись",
                    lambda: ask("Отменить запись?", "Заказ перейдёт в статус «Отменён».", "Отменить", lambda: self.move(order, "CANCELLED"), danger=True),
                )
            )
        if "CLIENT" in roles and order["status"] == "COMPLETED":
            self.list_box.add_widget(PrimaryButton("Оставить отзыв", lambda: self.review(order), accent=True))
        if "OWNER" in roles or "ADMIN" in roles:
            moves = [(status, label) for status, label in ADMIN_MOVES if status in allowed]
            if moves:
                self.list_box.add_widget(body("Статус", 13, MUTED, medium=True))
            else:
                finished = "Заказ выдан клиенту." if order["status"] == "COMPLETED" else "Заказ закрыт, статус уже не меняется."
                self.list_box.add_widget(body(finished, 14, MUTED))
            for status, label in moves:
                action = lambda status=status: self.move(order, status)
                if status == "CANCELLED":
                    action = lambda: ask("Отменить заказ?", "Клиент получит статус отмены.", "Отменить", lambda: self.move(order, "CANCELLED"), danger=True)
                widget = SecondaryButton(label, action) if status != "COMPLETED" else PrimaryButton(label, action)
                self.list_box.add_widget(widget)
            self.list_box.add_widget(self.amount)
            self.list_box.add_widget(
                grid(
                    [
                        PrimaryButton("Наличные", lambda: self.pay(order, "CASH", "PAYMENT")),
                        SecondaryButton("Безнал", lambda: self.pay(order, "CASHLESS", "PAYMENT")),
                    ],
                    2,
                    52,
                )
            )
        if "PHOTOGRAPHER" in roles:
            if "SHOOTING_COMPLETED" in allowed:
                self.list_box.add_widget(PrimaryButton("Съёмка завершена", lambda: self.move(order, "SHOOTING_COMPLETED")))
            if "PROCESSING" in allowed:
                self.list_box.add_widget(SecondaryButton("Передать в обработку", lambda: self.move(order, "PROCESSING")))
            self.list_box.add_widget(SecondaryButton("Загрузить фото", lambda: self.open("upload")))
            self.list_box.add_widget(SecondaryButton("Назначить ретушёра", lambda: self.open("assign_retouch")))
        self.list_box.add_widget(PrimaryButton("Галерея заказа", lambda: self.galleries(order), accent=True))

    def move(self, order, status):
        self.work(lambda: self.crm().api.request("POST", f"/orders/{order['id']}/transition", json={"status": status}), self.render)

    def pay(self, order, method, kind):
        from decimal import Decimal, InvalidOperation

        raw = self.amount.text.strip().replace(",", ".")
        try:
            if Decimal(raw) <= 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            self.show("Введите сумму больше нуля.")
            return
        payload = {"order_id": order["id"], "amount": raw, "method": method, "kind": kind}
        self.work(lambda: self.crm().api.request("POST", "/payments", json=payload), lambda *_args: self.on_pre_enter())

    def review(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "order_detail"
        self.open("review")

    def galleries(self, order):
        self.crm().draft["order_id"] = order["id"]
        self.crm().draft["return_to"] = "order_detail"
        self.open("client_galleries")


class GalleryScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="client_galleries", **kwargs)
        self._rows = []
        self._favorites_only = False

    def on_pre_enter(self):
        roles = set(self.crm().store.session()["profile"].get("roles") or [])
        client_only = "CLIENT" in roles and not ({"OWNER", "ADMIN", "PHOTOGRAPHER", "RETOUCHER"} & roles)
        if client_only:
            self.set_nav(CLIENT_NAV)
            self.bar.height = 0
        else:
            self.set_nav([])
            self.enable_back(lambda: self.open(_return_to(self)))
        order_id = self.crm().draft.get("order_id")
        path = "/galleries" + (f"?order_id={order_id}" if order_id else "")
        self.work(lambda: self.crm().api.cached("galleries" + path, lambda: self.crm().api.request("GET", path)), self.render)

    def render(self, rows):
        self.clear()
        self._rows = rows or []
        self.list_box.add_widget(body("Галерея", 32, bold=True))
        self.list_box.add_widget(body("Альбомы съёмок, а не список файлов.", 15, MUTED))
        self.list_box.add_widget(
            grid(
                [
                    SecondaryButton("Все альбомы", lambda: self._filter(False)) if self._favorites_only else PrimaryButton("Все альбомы", lambda: self._filter(False)),
                    PrimaryButton("Избранное", lambda: self._filter(True)) if self._favorites_only else SecondaryButton("Избранное", lambda: self._filter(True)),
                ],
                2,
                44,
            )
        )
        favorites = self.crm().store.favorite_ids()
        if self._favorites_only:
            tiles = []
            for gallery in self._rows:
                for index, photo in enumerate(gallery.get("photos") or []):
                    if str(photo.get("id")) not in favorites:
                        continue
                    tiles.append(
                        PhotoTile(
                            photo.get("signed_url") or "",
                            lambda gallery=gallery, index=index: self.photos(gallery, index),
                            True,
                            lambda photo=photo: self._toggle(photo),
                        )
                    )
            if not tiles:
                self.empty("В избранном пусто", "Отметьте кадры сердцем, и они соберутся здесь.", icon="heart-outline")
                return
            self.list_box.add_widget(PhotoGrid(tiles))
            return
        if not self._rows:
            self.empty("Альбомов пока нет", "Когда фотограф опубликует съёмку, она появится здесь.", icon="image-outline")
            return
        for gallery in self._rows:
            photos = gallery.get("photos") or []
            cover = photos[0].get("signed_url") if photos else ""
            state = "Опубликован" if gallery.get("is_published") else "Черновик"
            self.list_box.add_widget(
                Hero(
                    state,
                    gallery.get("title") or "Альбом",
                    f"{len(photos)} кадр." if len(photos) == 1 else f"{len(photos)} кадров",
                    cover,
                    lambda gallery=gallery: self.photos(gallery, 0),
                    height=210,
                )
            )

    def _filter(self, favorites_only):
        self._favorites_only = favorites_only
        self.render(self._rows)

    def _toggle(self, photo):
        self.crm().store.toggle_favorite(photo.get("id"))
        self.render(self._rows)

    def photos(self, gallery, index=0):
        self.crm().draft["gallery"] = gallery
        self.crm().draft["photo_index"] = index
        self.open("photo")


class PhotoScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Кадр", name="photo", **kwargs)

    def on_pre_enter(self):
        self.enable_back("client_galleries")
        gallery = self.crm().draft.get("gallery") or {}
        photos = gallery.get("photos") or []
        index = int(self.crm().draft.get("photo_index") or 0)
        if photos:
            index = max(0, min(index, len(photos) - 1))
        self.crm().draft["photo_index"] = index
        self.clear()
        self.list_box.add_widget(body(gallery.get("title") or "Альбом", 28, bold=True))
        if not photos:
            self.empty("В альбоме нет кадров", "Файлы появятся после загрузки.", icon="image-off-outline")
            return
        photo = photos[index]
        favorite = str(photo.get("id")) in self.crm().store.favorite_ids()
        self.list_box.add_widget(line(f"{index + 1} из {len(photos)} · {PHOTO_KIND.get(photo.get('kind'), photo.get('kind') or '')}", 13, MUTED))
        self.list_box.add_widget(Hero("", photo.get("filename") or "Кадр", "", photo.get("signed_url") or "", height=360))
        self.list_box.add_widget(
            grid(
                [
                    SecondaryButton("В избранное" if not favorite else "В избранном", lambda photo=photo: self._favorite(photo)),
                    SecondaryButton("Скачать", lambda photo=photo: self._download(photo)),
                ],
                2,
                48,
            )
        )
        if len(photos) > 1:
            self.list_box.add_widget(
                grid(
                    [
                        SecondaryButton("Предыдущий", lambda: self._step(-1)),
                        SecondaryButton("Следующий", lambda: self._step(1)),
                    ],
                    2,
                    48,
                )
            )

    def _step(self, delta):
        photos = (self.crm().draft.get("gallery") or {}).get("photos") or []
        if not photos:
            return
        index = int(self.crm().draft.get("photo_index") or 0) + delta
        self.crm().draft["photo_index"] = index % len(photos)
        self.on_pre_enter()

    def _favorite(self, photo):
        loved = self.crm().store.toggle_favorite(photo.get("id"))
        self.toast("Добавлено в избранное" if loved else "Убрано из избранного")
        self.on_pre_enter()

    def _download(self, photo):
        url = photo.get("signed_url")
        if not url:
            self.show("Ссылка на файл ещё не готова.")
            return
        webbrowser.open(url)
        self.toast("Открываем файл")


class ReviewScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Отзыв", name="review", **kwargs)
        self.stars = Stars(5)
        self.text = field("Как прошла съёмка")

    def on_pre_enter(self):
        self.enable_back("order_detail")
        self.clear()
        self.list_box.add_widget(body("Пара слов о съёмке", 28, bold=True))
        self.list_box.add_widget(body("Одна оценка на заказ. Её увидит студия.", 15, MUTED))
        self.list_box.add_widget(self.stars)
        self.list_box.add_widget(self.text)
        self.list_box.add_widget(PrimaryButton("Отправить", self.submit))

    def submit(self):
        rating = int(self.stars.value)
        if not 1 <= rating <= 5:
            self.show("Поставьте оценку от 1 до 5.")
            return
        payload = {"order_id": self.crm().draft["order_id"], "rating": rating, "text": self.text.text.strip() or None}
        self.work(lambda: self.crm().api.request("POST", "/reviews", json=payload), lambda *_args: self.open("order_detail"))


class LoyaltyScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Бонусы", name="loyalty", **kwargs)

    def on_pre_enter(self):
        self.enable_back("profile")
        self.work(lambda: self.crm().api.request("GET", "/loyalty/me"), self.render)

    def render(self, account):
        self.clear()
        self.list_box.add_widget(body("Бонусный счёт", 16, MUTED))
        self.list_box.add_widget(body(money(account.get("balance", 0)), 36, bold=True))
        self.list_box.add_widget(body("1 бонус = 1 ₽. Начисляются после завершённого заказа.", 14, MUTED))
        self.work(lambda: self.crm().api.request("GET", "/loyalty/me/transactions"), self.history)

    def history(self, rows):
        self.list_box.add_widget(Hairline())
        if not rows:
            self.empty("Операций ещё нет", "Начисления появятся после первой съёмки.", icon="gift-outline")
            return
        for row in rows:
            amount = row.get("amount")
            title = money(amount)
            caption = row.get("comment") or row.get("kind") or ""
            self.list_box.add_widget(info_row(str(caption), title))
            self.list_box.add_widget(line(short_date(row.get("created_at")), 12, MUTED))
