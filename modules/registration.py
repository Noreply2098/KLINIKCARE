"""Pendaftaran kunjungan dan antrean."""
from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QComboBox, QDateEdit, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget)

import config
from components import widgets as W
from components.forms import F, FormDialog, FormPanel
from components.theme import VISIT_TONES
from modules.base import BasePage
from modules.patients import clean_patient, patient_fields
from repositories import patients_repo, visits_repo
from services import doctor_service, patient_service, registration_service
from utils.timeutil import fmt_date, today

QUEUE_COLS = ["Antrean", "Pasien", "No. RM", "Dokter", "Tanggal", "Keluhan", "Status"]


def queue_rows(rows):
    return [[r["queue_no"], r["patient_name"], r["medical_record_no"], r["doctor_name"], fmt_date(r["visit_date"]),
             r["complaint"], (config.VISIT_LABELS[r["status"]], VISIT_TONES[r["status"]])] for r in rows]


def date_edit(min_today=False, default=None):
    d = QDateEdit()
    d.setCalendarPopup(True)
    d.setDisplayFormat("dd-MM-yyyy")
    t = today()
    if min_today:
        d.setMinimumDate(QDate(t.year, t.month, t.day))
    dd = default or t
    d.setDate(QDate(dd.year, dd.month, dd.day))
    return d


def py_date(qd: QDate) -> date:
    return date(qd.year(), qd.month(), qd.day())


class DoctorPicker(QWidget):
    """Tanggal kunjungan + dokter yang berpraktik pada tanggal tersebut."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.date = date_edit(True)
        self.doctor = QComboBox()
        self.doctor.setMinimumWidth(320)
        self.note = QLabel("")
        self.note.setObjectName("muted")
        for lbl, w in (("Tanggal kunjungan *", self.date), ("Dokter *", self.doctor)):
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(W.muted(lbl))
            col.addWidget(w)
            lay.addLayout(col)
        lay.addStretch(1)
        self.date.dateChanged.connect(self.reload)
        self.reload()

    def reload(self, *_):
        self.doctor.clear()
        try:
            docs = registration_service.available_doctors(self.page.conn, self.page.actor, py_date(self.date.date()).isoformat())
        except Exception as exc:
            self.doctor.addItem(str(exc), None)
            return
        for d in docs:
            self.doctor.addItem(f"{d['full_name']} - {d['specialization']} ({d['hours']})", d["id"])
        if not docs:
            self.doctor.addItem("Tidak ada dokter berpraktik pada tanggal ini", None)

    def values(self):
        return py_date(self.date.date()).isoformat(), self.doctor.currentData()


class RegistrationPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Pendaftaran & Antrean", "Daftarkan kunjungan pasien dan kelola antrean", "clipboard-plus"))
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs)
        self._build_old()
        self._build_new()
        self._build_queue()
        self._build_history()
        self.tabs.currentChanged.connect(lambda _: self.refresh())

    # ---------- pasien lama ----------
    def _build_old(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        self.old_q = QLineEdit()
        self.old_q.setPlaceholderText("Cari pasien aktif (nama / no. RM / telepon)")
        self.old_q.setClearButtonEnabled(True)
        self.old_q.textChanged.connect(self._load_old)
        lay.addWidget(self.old_q)
        self.old_table = W.DataTable(["No. RM", "Nama", "JK", "Umur", "Telepon"], page_size=5, searchable=False, min_height=190)
        lay.addWidget(self.old_table)
        self.old_sel = QLabel("Pilih pasien dari tabel di atas.")
        self.old_sel.setObjectName("muted")
        lay.addWidget(self.old_sel)
        self.old_picker = DoctorPicker(self)
        lay.addWidget(self.old_picker)
        lay.addWidget(W.muted("Keluhan awal *"))
        self.old_complaint = QPlainTextEdit()
        self.old_complaint.setFixedHeight(70)
        lay.addWidget(self.old_complaint)
        self.old_btn = W.button("Daftarkan Kunjungan", "primary", "clipboard-plus")
        self.old_btn.clicked.connect(self.register_old)
        row = QHBoxLayout()
        row.addWidget(self.old_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.old_table.selectionChanged.connect(self._old_selected)
        self.tabs.addTab(w, "Pasien Lama")

    def _load_old(self, *_):
        rows, _ = patient_service.search_patients(self.conn, self.actor, self.old_q.text() or None, "active", None, 1, 10_000)
        from utils.timeutil import age_from
        self.old_table.set_data([[r["medical_record_no"], r["full_name"], r["gender"], age_from(r["birth_date"]), r["phone"]] for r in rows],
                                [r["id"] for r in rows])

    def _old_selected(self):
        pid = self.old_table.current_payload()
        if pid:
            p = patients_repo.get(self.conn, pid)
            self.old_sel.setText(f"Pasien terpilih: {p['full_name']} ({p['medical_record_no']})")

    def register_old(self):
        pid = self.old_table.current_payload()
        if not pid:
            self.error("Pilih pasien terlebih dahulu.")
            return
        d, doc = self.old_picker.values()
        if not doc:
            self.error("Pilih dokter yang berpraktik pada tanggal tersebut.")
            return
        ok, vid = self.run(registration_service.register_visit, self.conn, self.actor, pid, doc, d,
                           self.old_complaint.toPlainText())
        if ok:
            q = visits_repo.get(self.conn, vid)["queue_no"]
            self.ctx.toast(f"Pendaftaran berhasil. Nomor antrean: {q}")
            self.old_complaint.clear()
            self.old_picker.reload()
            self.refresh()

    # ---------- pasien baru ----------
    def _build_new(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        self.new_form = FormPanel(patient_fields(), 2)
        lay.addWidget(self.new_form)
        self.new_picker = DoctorPicker(self)
        lay.addWidget(self.new_picker)
        lay.addWidget(W.muted("Keluhan awal *"))
        self.new_complaint = QPlainTextEdit()
        self.new_complaint.setFixedHeight(70)
        lay.addWidget(self.new_complaint)
        self.new_btn = W.button("Daftarkan Pasien Baru", "primary", "clipboard-plus")
        self.new_btn.clicked.connect(self.register_new)
        row = QHBoxLayout()
        row.addWidget(self.new_btn)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        self.tabs.addTab(w, "Pasien Baru")

    def register_new(self):
        d, doc = self.new_picker.values()
        if not doc:
            self.error("Pilih dokter yang berpraktik pada tanggal tersebut.")
            return
        ok, res = self.run(registration_service.register_new_patient_visit, self.conn, self.actor,
                           clean_patient(self.new_form.values()), doc, d, self.new_complaint.toPlainText())
        if ok:
            pid, vid = res
            p = patients_repo.get(self.conn, pid)
            q = visits_repo.get(self.conn, vid)["queue_no"]
            self.ctx.toast(f"Pasien baru {p['medical_record_no']} terdaftar. Nomor antrean: {q}")
            self.new_form.reset()
            self.new_complaint.clear()
            self.new_picker.reload()

    # ---------- antrean ----------
    def _build_queue(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.q_date = date_edit()
        self.q_doc = QComboBox()
        self.q_status = QComboBox()
        self.q_status.addItem("Semua status", "")
        for k, v in config.VISIT_LABELS.items():
            self.q_status.addItem(v, k)
        for lbl, wd in (("Tanggal", self.q_date), ("Dokter", self.q_doc), ("Status", self.q_status)):
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(W.muted(lbl))
            col.addWidget(wd)
            bar.addLayout(col)
        bar.addStretch(1)
        self.cancel_btn = W.button("Batalkan Kunjungan", "danger")
        self.cancel_btn.clicked.connect(self.cancel_visit)
        bar.addWidget(self.cancel_btn, 0, Qt.AlignBottom)
        lay.addLayout(bar)
        self.q_table = W.DataTable(QUEUE_COLS, page_size=10, searchable=False, min_height=300)
        lay.addWidget(self.q_table)
        self.q_date.dateChanged.connect(self._load_queue)
        self.q_doc.currentIndexChanged.connect(self._load_queue)
        self.q_status.currentIndexChanged.connect(self._load_queue)
        self.q_table.selectionChanged.connect(self._queue_sel)
        self.tabs.addTab(w, "Daftar Antrean")

    def _fill_doctors(self, combo):
        cur = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Semua dokter", 0)
        for d in doctor_service.list_doctors(self.conn, self.actor):
            combo.addItem(d["full_name"], d["id"])
        for i in range(combo.count()):
            if combo.itemData(i) == cur:
                combo.setCurrentIndex(i)
        combo.blockSignals(False)

    def _load_queue(self, *_):
        rows = registration_service.list_queue(self.conn, self.actor, py_date(self.q_date.date()), self.q_doc.currentData() or None,
                                               self.q_status.currentData() or None)
        self.q_table.set_data(queue_rows(rows), [r for r in rows])
        self._queue_sel()

    def _queue_sel(self):
        v = self.q_table.current_payload()
        self.cancel_btn.setEnabled(bool(v) and v["status"] == "waiting")

    def cancel_visit(self):
        v = self.q_table.current_payload()
        if not v:
            return

        def submit(vals):
            registration_service.cancel_visit(self.conn, self.actor, v["id"], vals["reason"])
        dlg = FormDialog(self, f"Batalkan Kunjungan - {v['patient_name']} (antrean {v['queue_no']})",
                         [F("reason", "Alasan pembatalan *", "multiline", span=2)], submit, "Ya, Batalkan", columns=2, width=460)
        if dlg.exec():
            self.ctx.toast("Kunjungan dibatalkan.")
            self._load_queue()

    # ---------- riwayat ----------
    def _build_history(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.h_from = date_edit(default=today().replace(day=1))
        self.h_to = date_edit()
        self.h_doc = QComboBox()
        self.h_q = QLineEdit()
        self.h_q.setPlaceholderText("Cari pasien / no. RM")
        for lbl, wd in (("Dari", self.h_from), ("Sampai", self.h_to), ("Dokter", self.h_doc), ("Pasien", self.h_q)):
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(W.muted(lbl))
            col.addWidget(wd)
            bar.addLayout(col)
        lay.addLayout(bar)
        self.h_table = W.DataTable(QUEUE_COLS, page_size=12, searchable=False, min_height=320)
        lay.addWidget(self.h_table)
        for sig in (self.h_from.dateChanged, self.h_to.dateChanged, self.h_doc.currentIndexChanged, self.h_q.textChanged):
            sig.connect(self._load_history)
        self.tabs.addTab(w, "Riwayat Pendaftaran")

    def _load_history(self, *_):
        rows = registration_service.list_visits(self.conn, self.actor, py_date(self.h_from.date()).isoformat(),
                                                py_date(self.h_to.date()).isoformat(), self.h_doc.currentData() or None, None,
                                                self.h_q.text() or None)
        self.h_table.set_data(queue_rows(rows))

    def refresh(self):
        i = self.tabs.currentIndex()
        if i == 0:
            self._load_old()
            self.old_picker.reload()
        elif i == 1:
            self.new_picker.reload()
        elif i == 2:
            self._fill_doctors(self.q_doc)
            self._load_queue()
        else:
            self._fill_doctors(self.h_doc)
            self._load_history()

    def on_navigate(self, patient_id=None, **_):
        if patient_id:
            self.tabs.setCurrentIndex(0)
            p = patients_repo.get(self.conn, patient_id)
            self.old_q.setText(p["medical_record_no"])
            self._load_old()
            self.old_table.select_payload(patient_id)
