"""Data dokter (admin)."""
from PySide6.QtWidgets import QHBoxLayout

from components import widgets as W
from components.forms import F, FormDialog
from modules.base import BasePage
from services import doctor_service


def _base_fields():
    return [F("full_name", "Nama dokter *"), F("specialization", "Spesialisasi *", placeholder="mis. Dokter Umum"),
            F("license_no", "Nomor izin praktik (SIP) *"), F("phone", "Nomor telepon *")]


class DoctorsPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Data Dokter", "Kelola dokter, spesialisasi, dan nomor izin praktik", "user-round"))
        bar = QHBoxLayout()
        self.add_btn = W.button("Tambah Dokter", "primary", "user-round")
        self.edit_btn = W.button("Ubah Data")
        self.toggle_btn = W.button("Nonaktifkan")
        for b in (self.add_btn, self.edit_btn, self.toggle_btn):
            bar.addWidget(b)
        bar.addStretch(1)
        self.body.addLayout(bar)
        self.table = W.DataTable(["Nama", "Spesialisasi", "No. SIP", "Telepon", "Akun", "Status"], page_size=12, min_height=320)
        self.body.addWidget(self.table)
        self.body.addStretch(1)
        self.add_btn.clicked.connect(self.add)
        self.edit_btn.clicked.connect(self.edit)
        self.toggle_btn.clicked.connect(self.toggle)
        self.table.selectionChanged.connect(self._sel)
        self._docs = {}

    def refresh(self):
        docs = doctor_service.list_doctors(self.conn, self.actor)
        self._docs = {d["id"]: d for d in docs}
        self.table.set_data([[d["full_name"], d["specialization"], d["license_no"], d["phone"], d["username"] or "-",
                              ("Aktif", "success") if d["is_active"] else ("Nonaktif", "muted")] for d in docs], [d["id"] for d in docs])
        self._sel()

    def _current(self):
        return self._docs.get(self.table.current_payload())

    def _sel(self):
        d = self._current()
        self.edit_btn.setEnabled(bool(d))
        self.toggle_btn.setEnabled(bool(d))
        if d:
            self.toggle_btn.setText("Nonaktifkan" if d["is_active"] else "Aktifkan")

    def add(self):
        fields = _base_fields() + [F("create_account", "Buat akun login dokter", "check", default=True, span=2),
                                   F("username", "Username akun", enabled_by="create_account"),
                                   F("password", "Password akun (min. 8, huruf+angka)", "password", enabled_by="create_account")]

        def submit(v):
            acct = {"username": v["username"], "password": v["password"]} if v["create_account"] else None
            doctor_service.create_doctor(self.conn, self.actor, create_account=acct, full_name=v["full_name"],
                                         specialization=v["specialization"], license_no=v["license_no"], phone=v["phone"])
        if FormDialog(self, "Tambah Dokter", fields, submit).exec():
            self.ctx.toast("Dokter berhasil ditambahkan.")
            self.refresh()

    def edit(self):
        d = self._current()
        if not d:
            return

        def submit(v):
            doctor_service.update_doctor(self.conn, self.actor, d["id"], **v)
        if FormDialog(self, f"Ubah Data - {d['full_name']}", _base_fields(), submit, "Simpan Perubahan", initial=d).exec():
            self.ctx.toast("Data dokter diperbarui.")
            self.refresh()

    def toggle(self):
        d = self._current()
        if not d:
            return
        target = not d["is_active"]
        if not target and not W.confirm(self, f"Nonaktifkan {d['full_name']}? Dokter tidak dapat menerima pendaftaran baru.", danger=True):
            return
        ok, _ = self.run(doctor_service.set_active, self.conn, self.actor, d["id"], target,
                         success="Dokter diaktifkan." if target else "Dokter dinonaktifkan.")
        if ok:
            self.refresh()
