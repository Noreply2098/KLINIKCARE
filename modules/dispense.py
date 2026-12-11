"""Penyerahan obat sesuai resep (resepsionis)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

import config
from components import widgets as W
from components.theme import RX_TONES
from modules.base import BasePage
from services import prescription_service
from utils.timeutil import fmt_date, fmt_datetime


class DispensePage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Penyerahan Obat", "Serahkan obat sesuai resep dokter (mendukung penyerahan sebagian)", "package"))
        bar = QHBoxLayout()
        self.status = QComboBox()
        for v, t in (("open", "Belum selesai"), ("", "Semua"), ("dispensed", "Sudah diserahkan")):
            self.status.addItem(t, v)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Cari pasien / no. RM")
        self.q.setClearButtonEnabled(True)
        bar.addWidget(self.status, 1)
        bar.addWidget(self.q, 3)
        self.body.addLayout(bar)
        self.table = W.DataTable(["Resep", "Tanggal", "Pasien", "No. RM", "Dokter", "Item", "Status", "Kunjungan"], page_size=7,
                                 searchable=False, min_height=250)
        self.body.addWidget(self.table)
        self.detail = W.Card()
        dl = QVBoxLayout(self.detail)
        dl.setContentsMargins(16, 12, 16, 14)
        self.title = QLabel()
        self.title.setObjectName("sectionTitle")
        self.title.setTextFormat(Qt.RichText)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("muted")
        dl.addWidget(self.title)
        dl.addWidget(self.note)
        self.items = QTableWidget(0, 5)
        self.items.setHorizontalHeaderLabels(["Obat", "Dosis & aturan", "Resep / diserahkan / stok", "Sisa", "Serahkan sekarang"])
        self.items.verticalHeader().setVisible(False)
        self.items.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.items.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.items.horizontalHeader().setStretchLastSection(True)
        self.items.setMinimumHeight(160)
        dl.addWidget(self.items)
        self.btn = W.button("Serahkan Obat", "primary", "package")
        self.btn.clicked.connect(self.dispense)
        dl.addWidget(self.btn, 0, Qt.AlignLeft)
        dl.addWidget(W.section("Riwayat Penyerahan"))
        self.history = W.DataTable(["Waktu", "Obat", "Jumlah", "Petugas"], page_size=6, searchable=False, min_height=120)
        dl.addWidget(self.history)
        self.body.addWidget(self.detail)
        self.detail.hide()
        self.body.addStretch(1)
        self.status.currentIndexChanged.connect(self.load)
        self.q.textChanged.connect(self.load)
        self.table.selectionChanged.connect(self.show_detail)
        self.spins, self._rx = {}, None

    def refresh(self):
        self.load()

    def load(self, *_):
        rows = prescription_service.list_prescriptions(self.conn, self.actor, None, self.q.text() or None)
        f = self.status.currentData()
        if f == "open":
            rows = [r for r in rows if r["status"] != "dispensed"]
        elif f == "dispensed":
            rows = [r for r in rows if r["status"] == "dispensed"]
        self.table.set_data([[f"#{r['id']}", fmt_date(r["visit_date"]), r["patient_name"], r["medical_record_no"], r["doctor_name"], r["item_count"],
                              (config.RX_LABELS[r["status"]], RX_TONES[r["status"]]),
                              ("Siap diserahkan", "success") if r["visit_status"] == "examined" else ("Belum selesai diperiksa", "muted")]
                             for r in rows], [r["id"] for r in rows])
        if not rows:
            self.detail.hide()

    def show_detail(self):
        rid = self.table.current_payload()
        if rid is None:
            return
        rx = prescription_service.get_prescription(self.conn, self.actor, rid)
        self._rx = rx
        self.detail.show()
        self.title.setText(f"Resep #{rx['id']} - {W.esc(rx['patient_name'])} ({rx['medical_record_no']})")
        can = rx["status"] != "dispensed" and rx["visit_status"] == "examined"
        self.note.setText(f"Dokter: {rx['doctor_name']}. Status: {config.RX_LABELS[rx['status']]}."
                          + (f" Catatan: {rx['notes']}." if rx["notes"] else "")
                          + ("" if can or rx["status"] == "dispensed" else " Obat hanya dapat diserahkan setelah pemeriksaan selesai."))
        self.items.setRowCount(len(rx["details"]))
        self.spins = {}
        for r, d in enumerate(rx["details"]):
            remaining = d["quantity"] - d["dispensed_qty"]
            self.items.setItem(r, 0, QTableWidgetItem(d["medicine_name"]))
            self.items.setItem(r, 1, QTableWidgetItem(f"{d['dosage']} - {d['instructions']}"))
            self.items.setItem(r, 2, QTableWidgetItem(f"{d['quantity']} / {d['dispensed_qty']} / stok {d['stock']} {d['unit']}"))
            self.items.setItem(r, 3, QTableWidgetItem(str(remaining)))
            sp = QSpinBox()
            sp.setRange(0, max(remaining, 0))
            sp.setEnabled(can and remaining > 0)
            self.items.setCellWidget(r, 4, sp)
            self.spins[d["id"]] = sp
        self.items.resizeRowsToContents()
        self.items.setFixedHeight(40 + 44 * max(len(rx["details"]), 1))
        self.btn.setEnabled(can)
        self.history.set_data([[fmt_datetime(h["created_at"]), h["medicine_name"], f"{h['quantity']} {h['unit']}", h["user_name"] or "-"]
                               for h in rx["history"]])

    def dispense(self):
        if not self._rx:
            return
        qty = {did: sp.value() for did, sp in self.spins.items()}
        ok, _ = self.run(prescription_service.dispense, self.conn, self.actor, self._rx["id"], qty,
                         success="Penyerahan obat dicatat. Stok dan tagihan diperbarui.")
        if ok:
            self.load()
            self.table.select_payload(self._rx["id"])
            self.show_detail()
