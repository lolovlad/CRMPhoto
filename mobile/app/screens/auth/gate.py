import os
import threading

from kivy.clock import Clock

from app.components.kit import GhostButton, PrimaryButton, SecondaryButton, Wordmark, body, gap
from app.components.ui import AppScreen, field


class SplashScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="splash", **kwargs)

    def on_enter(self):
        if os.environ.get("CRM_TOUR") == "1":
            return
        self.clear()
        self.list_box.add_widget(gap(48))
        self.list_box.add_widget(Wordmark())
        self.list_box.add_widget(body("Собираем студию, записи и фотографии.", 16, bold=False))
        session = self.crm().store.session()
        if not session["access_token"]:
            Clock.schedule_once(lambda *_args: self.open("login"), 0.45)
            return
        self.work(lambda: self.crm().api.request("GET", "/users/me"), self._profile)

    def _profile(self, profile):
        current = self.crm().store.session()
        self.crm().store.save_session(
            access_token=current["access_token"],
            refresh_token=current["refresh_token"],
            api_base=current["api_base"],
            profile=profile,
        )
        self.open(self.crm().route(profile))


class LoginScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("", name="login", **kwargs)
        self.identifier = field("Почта или телефон")
        self.password = field("Пароль", password=True)
        self.kicker = body("Частная студия", 14)

    def on_pre_enter(self):
        self.clear()
        self.show("")
        self.list_box.add_widget(gap(28))
        self.list_box.add_widget(Wordmark())
        self.list_box.add_widget(body("Записи, заказы и готовые кадры — в одном спокойном приложении.", 16))
        self.list_box.add_widget(self.kicker)
        self.list_box.add_widget(gap(8))
        self.list_box.add_widget(self.identifier)
        self.list_box.add_widget(self.password)
        self.list_box.add_widget(PrimaryButton("Войти", self.submit))
        self.list_box.add_widget(GhostButton("Создать аккаунт", lambda: self.open("register")))
        self.list_box.add_widget(GhostButton("Забыли пароль", lambda: self.open("recovery")))
        self._studio_name()

    def _studio_name(self):
        def load():
            try:
                return self.crm().api.request("GET", "/organization/public/demo-studio", retry=False)
            except Exception:
                return None

        def apply(org):
            if org and org.get("name"):
                self.kicker.text = org["name"]

        def run():
            org = load()
            Clock.schedule_once(lambda *_args: apply(org))

        threading.Thread(target=run, daemon=True).start()

    def submit(self):
        identifier = self.identifier.text.strip()
        password = self.password.text
        if not identifier or not password:
            self.show("Введите почту или телефон и пароль.")
            return
        self.work(lambda: self.crm().api.login(identifier, password), lambda profile: self.open(self.crm().route(profile)))


class RegisterScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Регистрация", name="register", **kwargs)
        self.name_field = field("ФИО")
        self.email = field("Почта")
        self.phone = field("Телефон")
        self.password = field("Пароль", password=True)
        self.slug = field("Код студии", text="demo-studio")

    def on_pre_enter(self):
        self.enable_back("login")
        self.clear()
        self.list_box.add_widget(body("Аккаунт клиента", 28, bold=True))
        self.list_box.add_widget(body("После регистрации откроется запись в студию.", 15))
        for widget in (self.name_field, self.email, self.phone, self.password, self.slug):
            self.list_box.add_widget(widget)
        self.list_box.add_widget(PrimaryButton("Создать аккаунт", self.submit))

    def submit(self):
        if not self.name_field.text.strip() or not self.password.text:
            self.show("Укажите имя и пароль.")
            return
        if not self.email.text.strip() and not self.phone.text.strip():
            self.show("Нужна почта или телефон.")
            return
        payload = {
            "full_name": self.name_field.text.strip(),
            "email": self.email.text.strip(),
            "phone": self.phone.text.strip(),
            "password": self.password.text,
            "organization_slug": self.slug.text.strip() or None,
        }
        self.work(lambda: self.crm().api.register(payload), lambda profile: self.open(self.crm().route(profile)))


class RecoveryScreen(AppScreen):
    def __init__(self, **kwargs):
        super().__init__("Пароль", name="recovery", **kwargs)
        self.identifier = field("Почта или телефон")
        self.code = field("Код из 6 цифр")
        self.password = field("Новый пароль", password=True)

    def on_pre_enter(self):
        self.enable_back("login")
        self.clear()
        self.list_box.add_widget(body("Восстановление доступа", 28, bold=True))
        self.list_box.add_widget(body("Сначала запросите код, затем задайте новый пароль.", 15))
        self.list_box.add_widget(self.identifier)
        self.list_box.add_widget(SecondaryButton("Получить код", self.ask))
        self.list_box.add_widget(gap(8))
        self.list_box.add_widget(self.code)
        self.list_box.add_widget(self.password)
        self.list_box.add_widget(PrimaryButton("Сохранить пароль", self.confirm))

    def ask(self):
        identifier = self.identifier.text.strip()
        if not identifier:
            self.show("Укажите почту или телефон.")
            return

        def done(response):
            code = (response or {}).get("dev_code")
            self.toast("Код отправлен." + (f" Для разработки: {code}" if code else ""))

        self.work(lambda: self.crm().api.request("POST", "/auth/recovery", json={"identifier": identifier}, retry=False), done)

    def confirm(self):
        if len(self.code.text.strip()) != 6 or not self.password.text:
            self.show("Введите код из 6 цифр и новый пароль.")
            return
        payload = {
            "identifier": self.identifier.text.strip(),
            "code": self.code.text.strip(),
            "new_password": self.password.text,
        }
        self.work(
            lambda: self.crm().api.request("POST", "/auth/recovery/confirm", json=payload, retry=False),
            lambda *_args: self.open("login"),
        )
