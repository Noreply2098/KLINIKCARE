"""Rekam medis (admin: hanya baca, sesuai kewenangan administratif)."""
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QTextBrowser, QVBoxLayout

from components import widgets as W
from modules.base import BasePage
from modules.registration import date_edit, py_date
from services import doctor_service, exam_service
from utils.timeutil import fmt_date, today


class RecordsPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Rekam Medis", "Tinjauan data pemeriksaan (hanya baca)", "activity"))
        bar = QHBoxLayout()
        self.f, self.t = date_edit(default=today().replace(day=1)), date_edit()
        self.doc, self.q = QComboBox(), QLineEdit()
        self.q.setPlaceholderText("Pasien / no. RM / diagnosis")
        for lbl, w in (("Dari", self.f), ("Sampai", self.t), ("Dokter", self.doc), ("Cari", self.q)):
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(W.muted(lbl))
            col.addWidget(w)
            bar.addLayout(col)
        self.body.addLayout(bar)
        self.table = W.DataTable(["Tanggal", "No. RM", "Pasien", "Dokter", "Diagnosis", "Tindakan", "Status"], page_size=8, searchable=False,
                                 min_height=270)
        self.body.addWidget(self.table)
        self.detail = QTextBrowser()
        self.detail.setMinimumHeight(170)
        self.body.addWidget(self.detail)
        self.body.addStretch(1)
        for sig in (self.f.dateChanged, self.t.dateChanged, self.doc.currentIndexChanged, self.q.textChanged):
            sig.connect(self.load)
        self.table.selectionChanged.connect(self.show_detail)

    def refresh(self):
        cur = self.doc.currentData()
        self.doc.blockSignals(True)
        self.doc.clear()
        self.doc.addItem("Semua dokter", 0)
        for d in doctor_service.list_doctors(self.conn, self.actor):
            self.doc.addItem(d["full_name"], d["id"])
        for i in range(self.doc.count()):
            if self.doc.itemData(i) == cur:
                self.doc.setCurrentIndex(i)
        self.doc.blockSignals(False)
        self.load()

    def load(self, *_):
        rows = exam_service.search_records(self.conn, self.actor, py_date(self.f.date()).isoformat(), py_date(self.t.date()).isoformat(),
                                           self.doc.currentData() or None, self.q.text() or None)
        self.table.set_data([[fmt_date(r["visit_date"]), r["medical_record_no"], r["patient_name"], r["doctor_name"], r["diagnosis"] or "-",
                              r["procedure_name"] or "-", ("Final", "success") if r["is_final"] else ("Draf", "warning")] for r in rows], rows)

    def show_detail(self):
        r = self.table.current_payload()
        if not r:
            self.detail.setHtml("<span style='color:#64748B'>Pilih rekam medis untuk melihat detail.</span>")
            return
        bp = f"{r['systolic']}/{r['diastolic']} mmHg" if r["systolic"] else "-"
        self.detail.setHtml(f"<p><b>{W.esc(r['patient_name'])}</b> - {fmt_date(r['visit_date'])} - {W.esc(r['doctor_name'])}<br>"
                            f"Keluhan: {W.esc(r['complaint'])}<br>TD: {bp} | Suhu: {r['temperature'] or '-'} °C | BB: {r['weight_kg'] or '-'} kg | "
                            f"TB: {r['height_cm'] or '-'} cm<br><b>Diagnosis: {W.esc(r['diagnosis'] or '-')}</b><br>"
                            f"Catatan dokter: {W.esc(r['doctor_notes'] or '-')}</p>")
