"""Jendela utama: sidebar navigasi + halaman."""
import importlib

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

import config
from components import icons, widgets as W
from core.permissions import menu_for
from modules.base import AppContext
from services import auth_service

PAGE_CLASSES = {
    "dashboard": ("modules.dashboard", "DashboardPage"),
    "registration": ("modules.registration", "RegistrationPage"),
    "queue_own": ("modules.examination", "QueuePage"),
    "exam": ("modules.examination", "ExamPage"),
    "patients": ("modules.patients", "PatientsPage"),
    "patients_doctor": ("modules.patients", "PatientsPage"),
    "doctors": ("modules.doctors", "DoctorsPage"),
    "schedules": ("modules.schedules", "SchedulesPage"),
    "schedules_view": ("modules.schedules", "SchedulesPage"),
    "schedules_own": ("modules.schedules", "SchedulesPage"),
    "records": ("modules.records", "RecordsPage"),
    "medicines": ("modules.medicines", "MedicinesPage"),
    "dispense": ("modules.dispense", "DispensePage"),
    "billing": ("modules.billing", "BillingPage"),
    "reports": ("modules.reports", "ReportsPage"),
    "users": ("modules.users", "UsersPage"),
    "settings": ("modules.settings", "SettingsPage"),
    "account": ("modules.account", "AccountPage"),
}


class MainWindow(QMainWindow):
    def __init__(self, conn, actor, on_logout=None):
        super().__init__()
        self.conn, self.actor, self.on_logout = conn, actor, on_logout
        self.ctx = AppContext(conn, actor, navigate=self.navigate, toast=self.toast)
        self.setWindowTitle(f"{config.APP_NAME} - {config.APP_TAGLINE}")
        self.resize(1360, 820)
        self.setMinimumSize(1000, 640)
        central = QWidget()
        central.setObjectName("content")
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self._toast = W.Toast(central)
        self.pages, self.menu_buttons = {}, {}
        self._build_menu()
        self.navigate(self.menu[0][0])

    # ---- sidebar ----
    def _build_sidebar(self):
        sb = QWidget()
        sb.setObjectName("sidebar")
        sb.setFixedWidth(250)
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(14, 18, 14, 16)
        lay.setSpacing(4)
        brand = QHBoxLayout()
        logo = QFrame()
        logo.setFixedSize(38, 38)
        logo.setStyleSheet(f"background:{config.COLORS['primary']}; border-radius:10px;")
        ll = QHBoxLayout(logo)
        ll.setContentsMargins(0, 0, 0, 0)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("heart-pulse", "#FFFFFF", 22))
        ic.setAlignment(Qt.AlignCenter)
        ll.addWidget(ic)
        brand.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(0)
        t = QLabel(config.APP_NAME)
        t.setObjectName("brandTitle")
        s = QLabel("Manajemen Klinik")
        s.setObjectName("brandSub")
        col.addWidget(t)
        col.addWidget(s)
        brand.addLayout(col, 1)
        lay.addLayout(brand)
        lay.addSpacing(12)
        card = QFrame()
        card.setObjectName("userCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(12, 9, 12, 9)
        cl.setSpacing(0)
        self.user_name = QLabel(self.actor["full_name"])
        self.user_name.setObjectName("userName")
        self.user_name.setWordWrap(True)
        role = QLabel(config.ROLE_LABELS[self.actor["role"]])
        role.setObjectName("userRole")
        cl.addWidget(self.user_name)
        cl.addWidget(role)
        lay.addWidget(card)
        lay.addSpacing(10)
        self.nav_layout = QVBoxLayout()
        self.nav_layout.setSpacing(2)
        lay.addLayout(self.nav_layout)
        lay.addStretch(1)
        out = QPushButton("  Keluar")
        out.setObjectName("logoutBtn")
        out.setIcon(icons.icon("log-out", "#CBD5E1", 18))
        out.setCursor(Qt.PointingHandCursor)
        out.clicked.connect(self.logout)
        lay.addWidget(out)
        return sb

    def _build_menu(self):
        self.menu = menu_for(self.actor)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for key, label, icon_name, _perm in self.menu:
            b = QPushButton("  " + label.replace("&", "&&"))
            b.setObjectName("navBtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            ic = QIcon()
            ic.addPixmap(icons.pixmap(icon_name, "#94A3B8", 18), QIcon.Normal, QIcon.Off)
            ic.addPixmap(icons.pixmap(icon_name, "#FFFFFF", 18), QIcon.Normal, QIcon.On)
            b.setIcon(ic)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _=False, k=key: self.navigate(k))
            self.group.addButton(b)
            self.nav_layout.addWidget(b)
            self.menu_buttons[key] = b

    # ---- navigasi ----
    def _page(self, key):
        if key not in self.pages:
            mod, cls = PAGE_CLASSES[key]
            page = getattr(importlib.import_module(mod), cls)(self.ctx)
            self.pages[key] = page
            self.stack.addWidget(page)
        return self.pages[key]

    def navigate(self, key, **kw):
        fresh = auth_service.refresh_actor(self.conn, self.actor["id"])
        if fresh is None:
            W.show_info(self, "Sesi Anda berakhir karena akun tidak aktif atau database dipulihkan. Silakan login kembali.")
            self.logout(record=False)
            return
        if key not in self.menu_buttons:
            return
        page = self._page(key)
        self.menu_buttons[key].setChecked(True)
        self.stack.setCurrentWidget(page)
        page.refresh()
        if kw:
            page.on_navigate(**kw)
        self.current_key = key

    def toast(self, message, kind="success"):
        self._toast.show_message(message, kind)

    def logout(self, record=True):
        if record:
            auth_service.logout(self.conn, self.actor)
        cb = self.on_logout
        self.close()
        if cb:
            cb()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._toast.isVisible():
            self._toast.move(self.width() - self._toast.width() - 24, self.height() - self._toast.height() - 24)
