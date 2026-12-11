"""Manajemen pengguna (admin)."""
from PySide6.QtWidgets import QHBoxLayout

import config
from components import widgets as W
from components.forms import F, FormDialog
from modules.base import BasePage
from services import user_service
from utils.timeutil import fmt_datetime


class UsersPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Manajemen Pengguna", "Kelola akun, role, dan status akun", "user-cog"))
        bar = QHBoxLayout()
        self.btns = {}
        for key, text, variant in (("add", "Tambah Akun", "primary"), ("edit", "Ubah Profil", None), ("reset", "Reset Password", None),
                                   ("toggle", "Nonaktifkan", None)):
            b = W.button(text, variant)
            self.btns[key] = b
            bar.addWidget(b)
        bar.addStretch(1)
        self.body.addLayout(bar)
        self.table = W.DataTable(["Username", "Nama", "Role", "Status", "Login terakhir"], page_size=12, min_height=320)
        self.body.addWidget(self.table)
        self.body.addWidget(W.muted("Akun dokter dibuat melalui menu Data Dokter agar terhubung dengan data dokter."))
        self.body.addStretch(1)
        self.btns["add"].clicked.connect(self.add)
        self.btns["edit"].clicked.connect(self.edit)
        self.btns["reset"].clicked.connect(self.reset)
        self.btns["toggle"].clicked.connect(self.toggle)
        self.table.selectionChanged.connect(self._sel)
        self._users = {}

    def refresh(self):
        users = user_service.list_users(self.conn, self.actor)
        self._users = {u["id"]: u for u in users}
        self.table.set_data([[u["username"], u["full_name"], config.ROLE_LABELS[u["role"]],
                              ("Aktif", "success") if u["is_active"] else ("Nonaktif", "muted"), fmt_datetime(u["last_login"])] for u in users],
                            [u["id"] for u in users])
        self._sel()

    def _current(self):
        return self._users.get(self.table.current_payload())

    def _sel(self):
        u = self._current()
        for k in ("edit", "reset", "toggle"):
            self.btns[k].setEnabled(bool(u))
        if u:
            self.btns["toggle"].setText("Nonaktifkan" if u["is_active"] else "Aktifkan")

    def add(self):
        roles = [(r, config.ROLE_LABELS[r]) for r in config.ROLES if r != "doctor"]

        def submit(v):
            user_service.create_user(self.conn, self.actor, v["username"], v["full_name"], v["role"], v["password"])
        fields = [F("username", "Username *"), F("full_name", "Nama lengkap *"), F("role", "Role *", "combo", options=roles),
                  F("password", "Password * (min. 8, huruf+angka)", "password")]
        if FormDialog(self, "Tambah Akun", fields, submit, "Buat Akun", width=520).exec():
            self.ctx.toast("Akun berhasil dibuat.")
            self.refresh()

    def edit(self):
        u = self._current()
        if not u:
            return
        roles = [(r, config.ROLE_LABELS[r]) for r in config.ROLES]

        def submit(v):
            user_service.update_user(self.conn, self.actor, u["id"], v["full_name"], v["role"])
        fields = [F("full_name", "Nama lengkap *", span=2), F("role", "Role *", "combo", options=roles, span=2)]
        if FormDialog(self, f"Ubah Profil - {u['username']}", fields, submit, "Simpan", columns=2, width=480, initial=u).exec():
            self.ctx.toast("Profil akun diperbarui.")
            self.refresh()

    def reset(self):
        u = self._current()
        if not u:
            return

        def submit(v):
            user_service.reset_password(self.conn, self.actor, u["id"], v["password"])
        if FormDialog(self, f"Reset Password - {u['username']}", [F("password", "Password baru * (min. 8, huruf+angka)", "password")],
                      submit, "Reset Password", width=460).exec():
            self.ctx.toast("Password berhasil direset.")

    def toggle(self):
        u = self._current()
        if not u:
            return
        target = not u["is_active"]
        if not target and not W.confirm(self, f"Nonaktifkan akun {u['username']}? Pengguna tidak dapat login.", danger=True):
            return
        ok, _ = self.run(user_service.set_active, self.conn, self.actor, u["id"], target,
                         success="Akun diaktifkan." if target else "Akun dinonaktifkan.")
        if ok:
            self.refresh()
