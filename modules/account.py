"""Akun saya: informasi dan ubah password."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

import config
from components import widgets as W
from components.forms import F, FormPanel
from modules.base import BasePage
from repositories import users_repo
from services import auth_service
from utils.timeutil import fmt_datetime


class AccountPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Akun Saya", "Informasi akun dan keamanan", "user-round"))
        self.info = QLabel()
        self.info.setTextFormat(Qt.RichText)
        card = W.Card()
        from PySide6.QtWidgets import QVBoxLayout
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.addWidget(W.section("Informasi Akun"))
        cl.addWidget(self.info)
        self.body.addWidget(card)
        card2 = W.Card()
        l2 = QVBoxLayout(card2)
        l2.setContentsMargins(16, 12, 16, 14)
        l2.addWidget(W.section("Ubah Password"))
        self.form = FormPanel([F("old", "Password lama", "password", span=2),
                               F("new", "Password baru (min. 8 karakter, huruf dan angka)", "password"),
                               F("confirm", "Konfirmasi password baru", "password")], 2)
        l2.addWidget(self.form)
        self.btn = W.button("Simpan Password", "primary")
        self.btn.clicked.connect(self.save)
        l2.addWidget(self.btn)
        self.body.addWidget(card2)
        self.body.addStretch(1)

    def refresh(self):
        u = users_repo.get(self.conn, self.actor["id"])
        self.info.setText(f"<b>Nama:</b> {W.esc(u['full_name'])}<br><b>Username:</b> {W.esc(u['username'])}<br>"
                          f"<b>Role:</b> {config.ROLE_LABELS[u['role']]}<br><b>Login terakhir:</b> {fmt_datetime(u['last_login'])}")

    def save(self):
        v = self.form.values()
        ok, _ = self.run(auth_service.change_password, self.conn, self.actor, v["old"], v["new"], v["confirm"],
                         success="Password berhasil diubah.")
        if ok:
            self.form.reset()
