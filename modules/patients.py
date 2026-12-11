"""Data pasien: pencarian, filter, tambah, edit, profil, riwayat."""
from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QTabWidget, QTextBrowser, QVBoxLayout, QWidget)

import config
from components import widgets as W
from components.forms import F, FormDialog
from components.theme import VISIT_TONES
from modules.base import BasePage
from services import patient_service
from utils.formatting import gender_label
from utils.timeutil import age_from, fmt_date, today

BLOOD_OPTIONS = [(None, "-"), ("A", "A"), ("B", "B"), ("AB", "AB"), ("O", "O")]
GENDER_OPTIONS = [("L", "Laki-laki"), ("P", "Perempuan")]


def patient_fields():
    return [F("full_name", "Nama lengkap *"), F("gender", "Jenis kelamin *", "combo", options=GENDER_OPTIONS, default="L"),
            F("birth_date", "Tanggal lahir *", "date", default=date(1990, 1, 1), min_date=date(1900, 1, 1), max_date=date.today()),
            F("phone", "Nomor telepon *", placeholder="08123456789"),
            F("address", "Alamat *", "multiline", span=2),
            F("blood_type", "Golongan darah", "combo", options=BLOOD_OPTIONS), F("allergies", "Alergi"),
            F("emergency_contact", "Kontak darurat", span=2)]


def clean_patient(values: dict) -> dict:
    v = dict(values)
    for k in ("allergies", "emergency_contact"):
        v[k] = v.get(k) or None
    return v


class PatientsPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.doctor_mode = not ctx.can("patients.view")
        self.can_write = ctx.can("patients.write")
        self.header = W.PageHeader("Pasien Saya" if self.doctor_mode else "Data Pasien",
                                   "Pasien yang pernah ditugaskan kepada Anda" if self.doctor_mode else "Kelola data dan riwayat pasien", "users")
        self.body.addWidget(self.header)
        bar = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Cari nama, no. RM, atau telepon")
        self.q.setClearButtonEnabled(True)
        self.status = QComboBox()
        for v, t in (("", "Semua status"), ("active", "Aktif"), ("inactive", "Nonaktif")):
            self.status.addItem(t, v)
        self.gender = QComboBox()
        for v, t in (("", "Semua jenis kelamin"), ("L", "Laki-laki"), ("P", "Perempuan")):
            self.gender.addItem(t, v)
        bar.addWidget(self.q, 3)
        bar.addWidget(self.status, 1)
        bar.addWidget(self.gender, 1)
        if self.can_write:
            self.add_btn = W.button("Tambah Pasien", "primary", "users")
            self.add_btn.clicked.connect(self.add_patient)
            bar.addWidget(self.add_btn)
        self.body.addLayout(bar)
        self.table = W.DataTable(["No. RM", "Nama", "JK", "Umur", "Telepon", "Status"], page_size=7, searchable=False, min_height=250)
        self.body.addWidget(self.table)
        self.q.textChanged.connect(self.refresh)
        self.status.currentIndexChanged.connect(self.refresh)
        self.gender.currentIndexChanged.connect(self.refresh)
        self.table.selectionChanged.connect(self.load_profile)
        # profil
        self.profile = W.Card()
        pl = QVBoxLayout(self.profile)
        pl.setContentsMargins(16, 12, 16, 14)
        self.p_title = QLabel()
        self.p_title.setObjectName("sectionTitle")
        self.p_info = QLabel()
        self.p_info.setTextFormat(Qt.RichText)
        self.p_info.setWordWrap(True)
        pl.addWidget(self.p_title)
        pl.addWidget(self.p_info)
        actions = QHBoxLayout()
        self.edit_btn = W.button("Edit Data", None, "settings")
        self.toggle_btn = W.button("Nonaktifkan")
        self.reg_btn = W.button("Daftarkan Kunjungan", "primary", "clipboard-plus")
        for b in (self.edit_btn, self.toggle_btn, self.reg_btn):
            actions.addWidget(b)
            b.setVisible(self.can_write)
        actions.addStretch(1)
        pl.addLayout(actions)
        self.edit_btn.clicked.connect(self.edit_patient)
        self.toggle_btn.clicked.connect(self.toggle_active)
        self.reg_btn.clicked.connect(lambda: self.ctx.navigate("registration", patient_id=self._pid))
        self.tabs = QTabWidget()
        self.visits_table = W.DataTable(["Tanggal", "Antrean", "Dokter", "Keluhan", "Status"], page_size=6, searchable=False, min_height=170)
        self.records_view = QTextBrowser()
        self.records_view.setMinimumHeight(200)
        self.tabs.addTab(self.visits_table, "Riwayat Kunjungan")
        self.tabs.addTab(self.records_view, "Riwayat Pemeriksaan")
        pl.addWidget(self.tabs)
        self.body.addWidget(self.profile)
        self.profile.hide()
        self.body.addStretch(1)
        self._pid = None
        self._patient = None

    def refresh(self, *_):
        rows, _total = patient_service.search_patients(self.conn, self.actor, self.q.text() or None,
                                                       self.status.currentData() or None, self.gender.currentData() or None, 1, 10_000)
        self.table.set_data([[r["medical_record_no"], r["full_name"], r["gender"], age_from(r["birth_date"]), r["phone"],
                              ("Aktif", "success") if r["is_active"] else ("Nonaktif", "muted")] for r in rows],
                            [r["id"] for r in rows])
        if self._pid and self.table.current_payload() is None and not rows:
            self.profile.hide()

    def select_patient(self, pid):
        self.table.select_payload(pid)

    def load_profile(self):
        pid = self.table.current_payload()
        if pid is None:
            return
        try:
            prof = patient_service.get_profile(self.conn, self.actor, pid)
        except Exception as exc:
            self.error(str(exc))
            return
        self._pid, p = pid, prof["patient"]
        self._patient = p
        self.profile.show()
        self.p_title.setText(f"{p['full_name']}  -  {p['medical_record_no']}")
        self.p_info.setText(
            f"<b>Jenis kelamin:</b> {gender_label(p['gender'])} &nbsp; <b>Tgl. lahir:</b> {fmt_date(p['birth_date'])} ({age_from(p['birth_date'])} th) "
            f"&nbsp; <b>Gol. darah:</b> {p['blood_type'] or '-'}<br><b>Telepon:</b> {W.esc(p['phone'])} &nbsp; "
            f"<b>Alergi:</b> {W.esc(p['allergies'] or '-')} &nbsp; <b>Kontak darurat:</b> {W.esc(p['emergency_contact'] or '-')}<br>"
            f"<b>Alamat:</b> {W.esc(p['address'])} &nbsp; <b>Status:</b> {'Aktif' if p['is_active'] else 'Nonaktif'}")
        self.toggle_btn.setText("Nonaktifkan" if p["is_active"] else "Aktifkan Kembali")
        self.reg_btn.setEnabled(bool(p["is_active"]))
        self.visits_table.set_data([[fmt_date(v["visit_date"]), v["queue_no"], v["doctor_name"], v["complaint"],
                                     (config.VISIT_LABELS[v["status"]], VISIT_TONES[v["status"]])] for v in prof["visits"]])
        if not prof["can_view_records"]:
            self.records_view.setHtml("<p style='color:#B45309'>Anda tidak memiliki kewenangan untuk melihat data pemeriksaan/diagnosis pasien.</p>")
        elif not prof["records"]:
            self.records_view.setHtml("<p style='color:#64748B'>Belum ada riwayat pemeriksaan.</p>")
        else:
            html = ""
            for r in prof["records"]:
                bp = f"{r['systolic']}/{r['diastolic']} mmHg" if r["systolic"] else "-"
                html += (f"<p><b>{fmt_date(r['visit_date'])} - {W.esc(r['doctor_name'])}</b><br>"
                         f"Keluhan: {W.esc(r['complaint'])}<br>TD: {bp} | Suhu: {r['temperature'] or '-'} °C | BB: {r['weight_kg'] or '-'} kg | "
                         f"TB: {r['height_cm'] or '-'} cm<br><b>Diagnosis: {W.esc(r['diagnosis'] or '(belum ada)')}</b><br>"
                         f"Tindakan: {W.esc(r['procedure_name'] or '-')}<br>Catatan: {W.esc(r['doctor_notes'] or '-')}</p><hr>")
            self.records_view.setHtml(html)

    # ---- aksi ----
    def add_patient(self):
        def submit(v):
            self._new_id = patient_service.create_patient(self.conn, self.actor, **clean_patient(v))
        dlg = FormDialog(self, "Tambah Pasien Baru", patient_fields(), submit, "Simpan Pasien")
        if dlg.exec():
            self.ctx.toast("Pasien berhasil didaftarkan. Nomor rekam medis dibuat otomatis.")
            self.refresh()
            self.select_patient(self._new_id)

    def edit_patient(self):
        if not self._patient:
            return
        p = self._patient

        def submit(v):
            patient_service.update_patient(self.conn, self.actor, p["id"], **clean_patient(v))
        dlg = FormDialog(self, f"Edit Pasien - {p['medical_record_no']}", patient_fields(), submit, "Simpan Perubahan", initial=p)
        if dlg.exec():
            self.ctx.toast("Data pasien diperbarui.")
            self.refresh()
            self.select_patient(p["id"])

    def toggle_active(self):
        p = self._patient
        if not p:
            return
        target = not p["is_active"]
        if not target and not W.confirm(self, f"Nonaktifkan pasien {p['full_name']}? Riwayat tetap tersimpan.", danger=True):
            return
        ok, _ = self.run(patient_service.set_active, self.conn, self.actor, p["id"], target,
                         success="Pasien diaktifkan." if target else "Pasien dinonaktifkan.")
        if ok:
            self.refresh()
            self.select_patient(p["id"])
