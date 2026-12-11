"""Dasar halaman GUI dan konteks aplikasi."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from components import widgets as W
from core.permissions import has_permission


class AppContext:
    """Konteks yang dibagikan ke semua halaman: koneksi, pengguna aktif, navigasi, notifikasi."""

    def __init__(self, conn, actor, navigate=None, toast=None):
        self.conn, self.actor = conn, actor
        self._navigate, self._toast = navigate, toast

    def navigate(self, page_key, **kw):
        if self._navigate:
            self._navigate(page_key, **kw)

    def toast(self, message, kind="success"):
        if self._toast:
            self._toast(message, kind)

    def can(self, permission) -> bool:
        return has_permission(self.actor, permission)


class BasePage(QWidget):
    """Halaman dengan area gulir. Subclass mengisi self.body (QVBoxLayout) dan mengimplementasikan refresh()."""

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        outer.addWidget(scroll)
        inner = QWidget()
        inner.setObjectName("content")
        scroll.setWidget(inner)
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(28, 22, 28, 28)
        self.body.setSpacing(12)

    @property
    def conn(self):
        return self.ctx.conn

    @property
    def actor(self):
        return self.ctx.actor

    def refresh(self):
        """Muat ulang data dari database."""

    def on_navigate(self, **kw):
        """Dipanggil ketika halaman dibuka dengan parameter dari halaman lain."""

    def run(self, fn, *args, success=None, **kw):
        return W.run(self, fn, *args, success=success, toast=self.ctx.toast, **kw)

    def error(self, msg):
        W.show_error(self, msg)
