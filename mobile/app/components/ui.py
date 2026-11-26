import threading

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivymd.app import MDApp
from kivymd.uix.screen import MDScreen

from app.components.kit import (
    EmptyState,
    GhostButton,
    IconButton,
    NavBar,
    NavItem,
    PrimaryButton,
    Surface,
    TextField,
    body,
    fill_line,
    line,
)
from app.theme import BG, ERROR, ERROR_BG, INK, MUTED, SUCCESS, SUCCESS_BG, money


class AppScreen(MDScreen):
    def __init__(self, heading: str = "", **kwargs):
        super().__init__(**kwargs)
        self.md_bg_color = BG
        self.heading = heading
        self._busy = False
        self._back = None
        self._toast = None
        root = BoxLayout(orientation="vertical")
        self.bar = BoxLayout(size_hint_y=None, height=dp(52) if heading else 0, padding=(dp(4), 0, dp(8), 0), spacing=dp(2))
        self.back_btn = IconButton("chevron-left", self._go_back)
        self.back_btn.opacity = 0
        self.back_btn.disabled = True
        self.back_btn.size_hint_x = None
        self.back_btn.width = 0
        self.header = fill_line(heading, 18, INK, bold=True, align="left")
        self.bar.add_widget(self.back_btn)
        self.bar.add_widget(self.header)
        self.loading = Surface(size_hint_y=None, height=0, radius=0, bg=BG, line=False)
        self.notice_wrap = BoxLayout(size_hint_y=None, height=0, padding=(dp(20), dp(6), dp(20), 0))
        self.notice = Surface(radius=12, bg=ERROR_BG, line=False, padding=(dp(12), 0))
        self.notice_label = fill_line("", 13, ERROR, align="left", medium=True)
        self.notice.add_widget(self.notice_label)
        self.notice_wrap.add_widget(self.notice)
        self.list_box = BoxLayout(
            orientation="vertical",
            spacing=dp(14),
            padding=(dp(20), dp(8), dp(20), dp(28)),
            size_hint_y=None,
        )
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroll = ScrollView(do_scroll_x=False, bar_width=0, scroll_type=["content"])
        scroll.add_widget(self.list_box)
        self.nav = NavBar()
        root.add_widget(self.bar)
        root.add_widget(self.loading)
        root.add_widget(self.notice_wrap)
        root.add_widget(scroll)
        root.add_widget(self.nav)
        self.add_widget(root)

    def crm(self):
        return MDApp.get_running_app()

    def clear(self) -> None:
        self.list_box.clear_widgets()

    def show(self, text: str, tone: str = "error") -> None:
        if self._toast:
            self._toast.cancel()
            self._toast = None
        message = text or ""
        self.notice_label.text = message
        if not message:
            self.notice_wrap.height = 0
            self.notice_wrap.opacity = 0
            return
        if tone == "success":
            self.notice.set_bg(SUCCESS_BG)
            self.notice_label.color = SUCCESS
        elif tone == "info":
            self.notice.set_bg(BG)
            self.notice_label.color = MUTED
        else:
            self.notice.set_bg(ERROR_BG)
            self.notice_label.color = ERROR
        self.notice_wrap.height = dp(52)
        self.notice_wrap.opacity = 1
        delay = 2.4 if tone == "success" else 4.5
        self._toast = Clock.schedule_once(self._hide_notice, delay)

    def _hide_notice(self, *_args) -> None:
        self._toast = None
        self.notice_label.text = ""
        self.notice_wrap.height = 0
        self.notice_wrap.opacity = 0

    def toast(self, text: str) -> None:
        self.show(text, tone="success")

    def open(self, name: str) -> None:
        if not self.manager or not name or name == self.manager.current:
            return
        history = self.crm().draft.setdefault("_history", [])
        if name == "login":
            history.clear()
        elif self.name not in {"splash", "login", "register", "recovery"}:
            history.append(self.name)
            if len(history) > 30:
                del history[:-30]
        self.manager.current = name

    def enable_back(self, target) -> None:
        self._back = target
        self.back_btn.disabled = False
        self.back_btn.opacity = 1
        self.back_btn.size_hint_y = 1
        self.back_btn.width = dp(48)
        self.bar.height = dp(52)

    def set_nav(self, items: list[tuple]) -> None:
        self.nav.clear_widgets()
        if not items:
            self.nav.height = 0
            return
        self.nav.height = dp(70)
        for item in items:
            label, target = item[0], item[1]
            icon = item[2] if len(item) > 2 else "circle-small"
            self.nav.add_widget(NavItem(label, icon, self.name == target, lambda target=target: self.open_from_nav(target)))

    def open_from_nav(self, name: str) -> None:
        if name == "client_galleries":
            self.crm().draft.pop("order_id", None)
            self.crm().draft.pop("return_to", None)
        self.open(name)

    def work(self, action, done) -> None:
        if self._busy:
            return
        self._busy = True
        self._set_loading(True)

        def run() -> None:
            try:
                result = action()
            except Exception as exc:
                # Bind now: Python clears the except name when this block ends,
                # and the callback runs later on the Kivy clock.
                Clock.schedule_once(lambda *_args, error=exc: self._failed(error))
            else:
                Clock.schedule_once(lambda *_args, value=result: self._done(done, value))

        threading.Thread(target=run, daemon=True).start()

    def _set_loading(self, active: bool) -> None:
        Animation.cancel_all(self.loading)
        if not active:
            self.loading.height = 0
            self.loading.opacity = 0
            return
        self.loading.height = dp(3)
        self.loading.opacity = 1
        self.loading.set_bg((0.71, 0.54, 0.41, 1))
        pulse = Animation(opacity=0.35, d=0.45) + Animation(opacity=1, d=0.45)
        pulse.repeat = True
        pulse.start(self.loading)

    def _failed(self, exc: Exception) -> None:
        self._busy = False
        self._set_loading(False)
        name = type(exc).__name__
        if name in {"ConnectError", "ConnectTimeout", "ReadTimeout", "NetworkError", "TimeoutException"}:
            self.show("Нет связи с сервером. Проверьте, что он запущен.")
            return
        self.show(str(exc) or "Не удалось выполнить запрос")

    def _done(self, done, result) -> None:
        self._busy = False
        self._set_loading(False)
        if not self.notice_label.text:
            self.show("")
        done(result)
        self.list_box.opacity = 0
        Animation(opacity=1, d=0.2, t="out_quad").start(self.list_box)

    def empty(self, title: str = "Пока пусто", message: str = "Когда появятся данные, они будут здесь.", action=None, on_action=None, icon="inbox-outline") -> None:
        self.list_box.add_widget(EmptyState(title, message, action, on_action, icon))

    def on_pre_leave(self, *_args) -> None:
        self.show("")

    def _go_back(self) -> None:
        app = self.crm()
        history = app.draft.get("_history") or []
        while history and history[-1] == self.name:
            history.pop()
        target = history.pop() if history else None
        if not target or target == self.name:
            explicit = self._back
            if isinstance(explicit, str) and explicit != self.name:
                target = explicit
            else:
                profile = app.store.session().get("profile") or {}
                target = app.route(profile) if profile else "login"
        if self.manager and target and target != self.manager.current:
            self.show("")
            self.manager.current = target


def title(text: str):
    return body(text, 28, INK, bold=True)


def subtitle(text: str):
    return body(text, 14, MUTED)


def button(text: str, callback, flat: bool = False):
    if flat:
        return GhostButton(text, callback)
    return PrimaryButton(text, callback)


def field(hint: str, password: bool = False, text: str = "") -> TextField:
    return TextField(hint, password=password, text=text)
