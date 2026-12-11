"""Tagihan dan pembayaran (resepsionis)."""
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QSpinBox, QVBoxLayout, QWidget)

import config
from components import widgets as W
from components.forms import F, FormPanel
from components.theme import INVOICE_TONES
from modules.base import BasePage
from services import billing_service
from utils.formatting import rupiah
from utils.timeutil import fmt_date, fmt_datetime


class BillingPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Pembayaran", "Tagihan, pembayaran tunai/transfer/QRIS, dan bukti pembayaran", "wallet"))
        bar = QHBoxLayout()
        self.status = QComboBox()
        for v, t in (("", "Semua status"), ("unpaid", "Belum dibayar"), ("partial", "Sebagian"), ("paid", "Lunas")):
            self.status.addItem(t, v)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Cari pasien / no. RM / no. tagihan")
        self.q.setClearButtonEnabled(True)
        bar.addWidget(self.status, 1)
        bar.addWidget(self.q, 3)
        self.body.addLayout(bar)
        self.table = W.DataTable(["No. Tagihan", "Tanggal", "Pasien", "Dokter", "Total", "Dibayar", "Sisa", "Status"], page_size=7,
                                 searchable=False, min_height=250)
        self.body.addWidget(self.table)
        self.detail = W.Card()
        dl = QVBoxLayout(self.detail)
        dl.setContentsMargins(16, 12, 16, 14)
        self.title = QLabel()
        self.title.setObjectName("sectionTitle")
        self.sub = QLabel()
        self.sub.setObjectName("muted")
        dl.addWidget(self.title)
        dl.addWidget(self.sub)
        self.items = W.DataTable(["Uraian", "Jumlah", "Harga", "Subtotal"], page_size=12, searchable=False, min_height=130)
        dl.addWidget(self.items)
        sums = QHBoxLayout()
        self.c_total, self.c_paid, self.c_rem = W.StatCard("Total tagihan", "", "", "navy"), W.StatCard("Sudah dibayar", "", "", "success"), \
            W.StatCard("Sisa tagihan", "", "", "danger")
        for c in (self.c_total, self.c_paid, self.c_rem):
            sums.addWidget(c)
        dl.addLayout(sums)
        # form bayar
        self.pay_box = QWidget()
        pl = QVBoxLayout(self.pay_box)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(W.section("Terima Pembayaran"))
        self.form = FormPanel([F("method", "Metode pembayaran", "combo", options=[(m, config.PAYMENT_LABELS[m]) for m in config.PAYMENT_METHODS]),
                               F("amount", "Nominal", "money", default=1, minimum=1, maximum=100_000_000, step=1000),
                               F("reference_no", "Nomor referensi (wajib untuk transfer/QRIS)"), F("note", "Catatan")], 2)
        pl.addWidget(self.form)
        self.pay_btn = W.button("Catat Pembayaran", "primary", "wallet")
        self.pay_btn.clicked.connect(self.pay)
        pl.addWidget(self.pay_btn, 0, Qt.AlignLeft)
        dl.addWidget(self.pay_box)
        self.paid_note = QLabel("Tagihan sudah lunas dan tidak dapat menerima pembayaran baru.")
        self.paid_note.setStyleSheet("color:#15803D; font-weight:600;")
        dl.addWidget(self.paid_note)
        dl.addWidget(W.section("Riwayat Transaksi"))
        self.pay_table = W.DataTable(["No. Transaksi", "Waktu", "Metode", "Jumlah", "Referensi", "Kasir"], page_size=6, searchable=False, min_height=120)
        dl.addWidget(self.pay_table)
        self.receipt_btn = W.button("Cetak Bukti Pembayaran (PDF)", None, "file-text")
        self.receipt_btn.clicked.connect(self.receipt)
        dl.addWidget(self.receipt_btn, 0, Qt.AlignLeft)
        self.body.addWidget(self.detail)
        self.detail.hide()
        self.body.addStretch(1)
        self.status.currentIndexChanged.connect(self.load)
        self.q.textChanged.connect(self.load)
        self.table.selectionChanged.connect(self.show_detail)
        self.pay_table.selectionChanged.connect(lambda: self.receipt_btn.setEnabled(self.pay_table.current_payload() is not None))
        self._inv = None

    def refresh(self):
        self.load()

    def load(self, *_):
        invs = billing_service.list_invoices(self.conn, self.actor, self.status.currentData() or None, self.q.text() or None)
        self.table.set_data([[i["invoice_no"], fmt_date(i["visit_date"]), i["patient_name"], i["doctor_name"], rupiah(i["total_amount"]),
                              rupiah(i["paid_amount"]), rupiah(i["total_amount"] - i["paid_amount"]),
                              (config.INVOICE_LABELS[i["status"]], INVOICE_TONES[i["status"]])] for i in invs], [i["id"] for i in invs])
        if not invs:
            self.detail.hide()

    def show_detail(self):
        iid = self.table.current_payload()
        if iid is None:
            return
        self._show(iid)

    def _show(self, iid):
        inv = billing_service.get_invoice(self.conn, self.actor, iid)
        self._inv = inv
        self.detail.show()
        self.title.setText(f"{inv['invoice_no']} - {inv['patient_name']} ({inv['medical_record_no']})")
        self.sub.setText(f"Dokter: {inv['doctor_name']}  |  Kunjungan: {fmt_date(inv['visit_date'])}  |  Status: {config.INVOICE_LABELS[inv['status']]}")
        self.items.set_data([[it["description"], it["quantity"], rupiah(it["unit_price"]), rupiah(it["subtotal"])] for it in inv["items"]])
        self.c_total.v.setText(rupiah(inv["total_amount"]))
        self.c_paid.v.setText(rupiah(inv["paid_amount"]))
        self.c_rem.v.setText(rupiah(inv["remaining"]))
        paid = inv["status"] == "paid"
        self.pay_box.setVisible(not paid)
        self.paid_note.setVisible(paid)
        if not paid:
            sp = self.form.widgets["amount"]
            sp.setMaximum(max(inv["remaining"], 1))
            sp.setValue(max(inv["remaining"], 1))
            for k in ("reference_no", "note"):
                self.form.set_value(k, "")
        self.pay_table.set_data([[p["payment_no"], fmt_datetime(p["paid_at"]), config.PAYMENT_LABELS[p["method"]], rupiah(p["amount"]),
                                  p["reference_no"] or "-", p["received_by_name"] or "-"] for p in inv["payments"]], [p["id"] for p in inv["payments"]])
        self.receipt_btn.setEnabled(False)

    def pay(self):
        if not self._inv:
            return
        v = self.form.values()
        ok, pid = self.run(billing_service.pay, self.conn, self.actor, self._inv["id"], int(v["amount"]), v["method"], v["reference_no"], v["note"])
        if ok:
            iid = self._inv["id"]
            self.ctx.toast("Pembayaran berhasil dicatat.")
            self.load()
            self.table.select_payload(iid)
            self._show(iid)
            self.pay_table.select_payload(pid)

    def receipt(self):
        pid = self.pay_table.current_payload()
        if pid is None:
            self.error("Pilih transaksi pembayaran pada riwayat transaksi terlebih dahulu.")
            return
        ok, data = self.run(billing_service.receipt_pdf, self.conn, self.actor, pid)
        if not ok:
            return
        pay = billing_service.get_payment(self.conn, self.actor, pid)
        path, _ = QFileDialog.getSaveFileName(self, "Simpan bukti pembayaran", f"bukti_{pay['payment_no']}.pdf", "PDF (*.pdf)")
        if path:
            with open(path, "wb") as fh:
                fh.write(data)
            self.ctx.toast("Bukti pembayaran disimpan.")
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
