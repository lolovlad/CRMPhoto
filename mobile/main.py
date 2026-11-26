from kivy.config import Config

Config.set("graphics", "width", "420")
Config.set("graphics", "height", "840")

from kivy.core.window import Window
from kivy.uix.screenmanager import FadeTransition, ScreenManager
from kivy.utils import platform
from kivymd.app import MDApp

from app.theme import BG

from app.screens.auth.gate import LoginScreen, RecoveryScreen, RegisterScreen, SplashScreen
from app.screens.client.flow import (
    BookingConfirmScreen,
    BookingPlaceScreen,
    BookingTimeScreen,
    CategoriesScreen,
    ClientBookings,
    ClientHome,
    ClientOrders,
    ClientPayments,
    ServiceScreen,
)
from app.screens.common import (
    GalleryScreen,
    LoyaltyScreen,
    NotificationsScreen,
    OrderDetailScreen,
    PhotoScreen,
    ProfileScreen,
    ReviewScreen,
    SettingsScreen,
)
from app.screens.staff.flow import (
    AssignRetouch,
    OrganizationScreen,
    PhotoHome,
    PhotoSchedule,
    RetouchHome,
    RetouchTask,
    StaffAnalytics,
    StaffClient,
    StaffClients,
    StaffCreateOrder,
    StaffExpenses,
    StaffFinance,
    StaffHome,
    StaffMore,
    StaffOrders,
    StaffPeople,
    StaffSchedule,
    StaffServices,
    StaffStudios,
    UploadScreen,
)
from app.services.api import APIClient
from app.storage.local import LocalStore


class CRMApp(MDApp):
    def build(self):
        self.title = "Фотостудия"
        self.theme_cls.theme_style = "Light"
        self.theme_cls.primary_palette = "Brown"
        self.theme_cls.primary_hue = "700"
        Window.clearcolor = BG
        self.android = platform == "android"
        self.store = LocalStore()
        self.api = APIClient(self.store)
        self.draft = {}
        manager = ScreenManager(transition=FadeTransition(duration=0.16))
        for screen in (
            SplashScreen(),
            LoginScreen(),
            RegisterScreen(),
            RecoveryScreen(),
            ClientHome(),
            ClientBookings(),
            CategoriesScreen(),
            ServiceScreen(),
            BookingPlaceScreen(),
            BookingTimeScreen(),
            BookingConfirmScreen(),
            ClientOrders(),
            ClientPayments(),
            OrderDetailScreen(),
            GalleryScreen(),
            PhotoScreen(),
            ReviewScreen(),
            LoyaltyScreen(),
            ProfileScreen(),
            SettingsScreen(),
            NotificationsScreen(),
            StaffHome(),
            StaffOrders(),
            StaffCreateOrder(),
            StaffClients(),
            StaffClient(),
            StaffMore(),
            StaffSchedule(),
            StaffFinance(),
            StaffExpenses(),
            StaffAnalytics(),
            StaffPeople(),
            StaffServices(),
            StaffStudios(),
            OrganizationScreen(),
            PhotoHome(),
            PhotoSchedule(),
            UploadScreen(),
            AssignRetouch(),
            RetouchHome(),
            RetouchTask(),
        ):
            manager.add_widget(screen)
        return manager

    def route(self, profile: dict) -> str:
        roles = set(profile.get("roles") or [])
        if "OWNER" in roles or "ADMIN" in roles:
            return "staff_home"
        if "PHOTOGRAPHER" in roles:
            return "photo_home"
        if "RETOUCHER" in roles:
            return "retouch_home"
        return "client_home"


if __name__ == "__main__":
    CRMApp().run()
