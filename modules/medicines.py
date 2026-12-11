"""Manajemen obat: data, stok masuk/keluar, riwayat, peringatan."""
from datetime import date

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QTabWidget, QVBoxLayout, QWidget

from components import widgets as W
from components.forms import F, FormDialog
from modules.base import BasePage
from services import medicine_service
from utils.formatting import rupiah
from utils.timeutil import fmt_date, fmt_datetime, today


def _status(m):
    if not m["is_active"]:
        return ("Nonaktif", "muted")
    if m["is_expired"]:
        return ("Kedaluwarsa", "danger")
    if m["is_low"]:
        return ("Stok menipis", "warning")
    if m["is_near_expiry"]:
        return ("Segera kedaluwarsa", "warning")
    return ("Normal", "success")


def _fields(new):
    f = [F("code", "Kode obat *"), F("name", "Nama obat *"), F("category", "Kategori *"), F("unit", "Satuan *", placeholder="tablet / botol"),
         F("price", "Harga satuan *", "money", maximum=100_000_000, step=500), F("min_stock", "Stok minimum", "int", default=20, maximum=100000),
         F("has_expiry", "Memiliki tanggal kedaluwarsa", "check", default=True),
         F("expiry_date", "Tanggal kedaluwarsa", "date", default=date.today(), enabled_by="has_expiry", min_date=date(2000, 1, 1),
           max_date=date(2100, 1, 1))]
    if new:
        f.append(F("initial_stock", "Stok awal", "int", maximum=1_000_000))
    return f


class MedicinesPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.manage = ctx.can("medicines.manage")
        self.body.addWidget(W.PageHeader("Manajemen Obat", "Data obat, stok, riwayat, dan peringatan", "pill"))
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs)
        # daftar
        w = QWidget()
        lay = QVBoxLayout(w)
        bar = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText("Cari nama atau kode obat")
        self.q.setClearButtonEnabled(True)
        self.cat = QComboBox()
        bar.addWidget(self.q, 3)
        bar.addWidget(self.cat, 1)
        self.btns = {}
        if self.manage:
            for key, text, variant in (("add", "Tambah Obat", "primary"), ("edit", "Ubah", None), ("in", "Stok Masuk", None),
                                       ("out", "Stok Keluar", None), ("toggle", "Nonaktifkan", None)):
                b = W.button(text, variant)
                self.btns[key] = b
                bar.addWidget(b)
            self.btns["add"].clicked.connect(self.add)
            self.btns["edit"].clicked.connect(self.edit)
            self.btns["in"].clicked.connect(self.stock_in)
            self.btns["out"].clicked.connect(self.stock_out)
            self.btns["toggle"].clicked.connect(self.toggle)
        lay.addLayout(bar)
        self.table = W.DataTable(["Kode", "Nama", "Kategori", "Satuan", "Harga", "Stok", "Min", "Kedaluwarsa", "Status"], page_size=10,
                                 searchable=False, min_height=330)
        lay.addWidget(self.table)
        self.tabs.addTab(w, "Daftar Obat")
        # peringatan
        self.alert_view = QLabel()
        self.alert_view.setWordWrap(True)
        aw = QWidget()
        al = QVBoxLayout(aw)
        al.addWidget(self.alert_view)
        al.addStretch(1)
        self.tabs.addTab(aw, "Peringatan")
        # riwayat
        mw = QWidget()
        ml = QVBoxLayout(mw)
        mb = QHBoxLayout()
        self.mv_med, self.mv_type = QComboBox(), QComboBox()
        for v, t in ((None, "Masuk & keluar"), ("in", "Masuk"), ("out", "Keluar")):
            self.mv_type.addItem(t, v)
        mb.addWidget(self.mv_med, 2)
        mb.addWidget(self.mv_type, 1)
        ml.addLayout(mb)
        self.mv_table = W.DataTable(["Waktu", "Obat", "Jenis", "Jumlah", "Stok sebelum", "Stok sesudah", "Catatan", "Petugas"], page_size=12,
                                    searchable=False, min_height=330)
        ml.addWidget(self.mv_table)
        self.tabs.addTab(mw, "Riwayat Stok")
        self.q.textChanged.connect(self.load)
        self.cat.currentIndexChanged.connect(self.load)
        self.mv_med.currentIndexChanged.connect(self.load_movements)
        self.mv_type.currentIndexChanged.connect(self.load_movements)
        self.table.selectionChanged.connect(self._sel)
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        self._meds = {}
        self.body.addStretch(1)

    def refresh(self):
        cur = self.cat.currentData()
        self.cat.blockSignals(True)
        self.cat.clear()
        self.cat.addItem("Semua kategori", None)
        for c in medicine_service.categories(self.conn, self.actor):
            self.cat.addItem(c, c)
        for i in range(self.cat.count()):
            if self.cat.itemData(i) == cur:
                self.cat.setCurrentIndex(i)
        self.cat.blockSignals(False)
        self.load()
        self._load_alerts()
        cur_m = self.mv_med.currentData()
        self.mv_med.blockSignals(True)
        self.mv_med.clear()
        self.mv_med.addItem("Semua obat", None)
        for m in medicine_service.list_medicines(self.conn, self.actor):
            self.mv_med.addItem(f"{m['code']} - {m['name']}", m["id"])
        for i in range(self.mv_med.count()):
            if self.mv_med.itemData(i) == cur_m:
                self.mv_med.setCurrentIndex(i)
        self.mv_med.blockSignals(False)
        self.load_movements()

    def load(self, *_):
        meds = medicine_service.list_medicines(self.conn, self.actor, self.q.text() or None, self.cat.currentData())
        self._meds = {m["id"]: m for m in meds}
        self.table.set_data([[m["code"], m["name"], m["category"], m["unit"], rupiah(m["price"]), m["stock"], m["min_stock"],
                              fmt_date(m["expiry_date"]), _status(m)] for m in meds], [m["id"] for m in meds])
        self._sel()

    def _load_alerts(self):
        a = medicine_service.alerts(self.conn, self.actor)
        html = ""
        for title, key, color in (("Kedaluwarsa", "expired", "#B91C1C"), ("Stok menipis", "low_stock", "#B45309"),
                                  ("Segera kedaluwarsa", "near_expiry", "#B45309")):
            if a[key]:
                html += f"<h3 style='color:{color}'>{title} ({len(a[key])})</h3><ul>"
                html += "".join(f"<li><b>{W.esc(m['name'])}</b> - stok {m['stock']} {W.esc(m['unit'])} (min {m['min_stock']}), "
                                f"kedaluwarsa {fmt_date(m['expiry_date'])}</li>" for m in a[key]) + "</ul>"
        self.alert_view.setText(html or "<p style='color:#15803D'><b>Tidak ada peringatan stok maupun kedaluwarsa.</b></p>")

    def load_movements(self, *_):
        mv = medicine_service.movements(self.conn, self.actor, self.mv_med.currentData(), None, None, self.mv_type.currentData())
        self.mv_table.set_data([[fmt_datetime(r["created_at"]), r["medicine_name"], ("Masuk", "success") if r["movement_type"] == "in" else ("Keluar", "warning"),
                                 r["quantity"], r["stock_before"], r["stock_after"], r["note"] or "-", r["user_name"] or "-"] for r in mv])

    def _current(self):
        return self._meds.get(self.table.current_payload())

    def _sel(self):
        if not self.manage:
            return
        m = self._current()
        for k in ("edit", "in", "out", "toggle"):
            self.btns[k].setEnabled(bool(m))
        if m:
            self.btns["toggle"].setText("Nonaktifkan" if m["is_active"] else "Aktifkan")

    def _data(self, v):
        return dict(code=v["code"], name=v["name"], category=v["category"], unit=v["unit"], price=int(v["price"]),
                    min_stock=int(v["min_stock"]), expiry_date=v["expiry_date"] if v["has_expiry"] else None)

    def add(self):
        def submit(v):
            medicine_service.create_medicine(self.conn, self.actor, initial_stock=int(v.get("initial_stock") or 0), **self._data(v))
        if FormDialog(self, "Tambah Obat", _fields(True), submit).exec():
            self.ctx.toast("Obat berhasil ditambahkan.")
            self.refresh()

    def edit(self):
        m = self._current()
        if not m:
            return

        def submit(v):
            medicine_service.update_medicine(self.conn, self.actor, m["id"], **self._data(v))
        init = dict(m, has_expiry=bool(m["expiry_date"]), expiry_date=m["expiry_date"] or date.today())
        if FormDialog(self, f"Ubah Obat - {m['name']}", _fields(False), submit, "Simpan Perubahan", initial=init).exec():
            self.ctx.toast("Data obat diperbarui (perubahan harga tidak memengaruhi tagihan lama).")
            self.refresh()

    def stock_in(self):
        m = self._current()
        if not m:
            return

        def submit(v):
            medicine_service.add_stock(self.conn, self.actor, m["id"], int(v["qty"]), v["note"] or None,
                                       v["expiry"] if v["upd"] else None)
        fields = [F("qty", "Jumlah masuk *", "int", default=10, minimum=1, maximum=1_000_000), F("note", "Catatan", placeholder="mis. pembelian supplier"),
                  F("upd", "Perbarui tanggal kedaluwarsa", "check", span=2),
                  F("expiry", "Kedaluwarsa baru", "date", default=date.today(), enabled_by="upd", max_date=date(2100, 1, 1))]
        if FormDialog(self, f"Stok Masuk - {m['name']} (stok {m['stock']})", fields, submit, "Tambah Stok", width=520).exec():
            self.ctx.toast("Stok masuk dicatat.")
            self.refresh()

    def stock_out(self):
        m = self._current()
        if not m:
            return

        def submit(v):
            medicine_service.remove_stock(self.conn, self.actor, m["id"], int(v["qty"]), v["reason"])
        fields = [F("qty", "Jumlah keluar *", "int", default=1, minimum=1, maximum=1_000_000), F("reason", "Alasan * (rusak/kedaluwarsa/dll.)")]
        if FormDialog(self, f"Stok Keluar Manual - {m['name']} (stok {m['stock']})", fields, submit, "Kurangi Stok", width=520).exec():
            self.ctx.toast("Stok keluar dicatat.")
            self.refresh()

    def toggle(self):
        m = self._current()
        if not m:
            return
        target = not m["is_active"]
        if not target and not W.confirm(self, f"Nonaktifkan {m['name']}? Riwayat transaksi tetap tersimpan.", danger=True):
            return
        ok, _ = self.run(medicine_service.set_active, self.conn, self.actor, m["id"], target,
                         success="Obat diaktifkan." if target else "Obat dinonaktifkan.")
        if ok:
            self.refresh()
