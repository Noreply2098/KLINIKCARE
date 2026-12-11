"""Pengaturan klinik, backup/pemulihan database, audit log."""
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QTabWidget, QVBoxLayout, QWidget

from components import widgets as W
from components.forms import F, FormPanel
from modules.base import BasePage
from modules.registration import date_edit, py_date
from services import settings_service
from utils.timeutil import fmt_datetime, today


class SettingsPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Pengaturan", "Identitas klinik, tarif, backup database, dan audit log", "settings"))
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs)
        # identitas
        w = QWidget()
        lay = QVBoxLayout(w)
        self.form = FormPanel([F("clinic_name", "Nama klinik"), F("clinic_phone", "Nomor telepon"),
                               F("clinic_address", "Alamat", "multiline", span=2), F("operating_hours", "Jam operasional", span=2),
                               F("consultation_fee", "Tarif konsultasi", "money", maximum=100_000_000, step=5000),
                               F("default_min_stock", "Batas stok minimum default", "int", maximum=100000),
                               F("expiry_warning_days", "Peringatan kedaluwarsa (hari)", "int", minimum=1, maximum=730, default=60)], 2)
        lay.addWidget(self.form)
        self.save_btn = W.button("Simpan Pengaturan", "primary")
        self.save_btn.clicked.connect(self.save)
        lay.addWidget(self.save_btn, 0, Qt.AlignLeft)
        lay.addWidget(W.muted("Tarif konsultasi baru berlaku untuk tagihan berikutnya; tagihan lama tidak berubah."))
        lay.addStretch(1)
        self.tabs.addTab(w, "Identitas & Tarif")
        # backup
        bw = QWidget()
        bl = QVBoxLayout(bw)
        row = QHBoxLayout()
        self.b_new = W.button("Buat Backup Sekarang", "primary", "settings")
        self.b_restore = W.button("Pulihkan dari Backup Terpilih", "danger")
        self.b_file = W.button("Pulihkan dari File...", "danger")
        self.b_check = W.button("Periksa Integritas")
        for b in (self.b_new, self.b_restore, self.b_file, self.b_check):
            row.addWidget(b)
        row.addStretch(1)
        bl.addLayout(row)
        self.b_table = W.DataTable(["File", "Ukuran (KB)", "Dibuat"], page_size=10, searchable=False, min_height=280)
        bl.addWidget(self.b_table)
        bl.addWidget(W.muted("Backup memakai SQLite backup API. Sebelum pemulihan, backup pengaman dibuat otomatis."))
        self.tabs.addTab(bw, "Backup & Pemulihan")
        self.b_new.clicked.connect(self.backup)
        self.b_restore.clicked.connect(self.restore_selected)
        self.b_file.clicked.connect(self.restore_file)
        self.b_check.clicked.connect(self.check)
        # audit
        aw = QWidget()
        al = QVBoxLayout(aw)
        bar = QHBoxLayout()
        self.a_f, self.a_t = date_edit(default=today().replace(day=1)), date_edit()
        self.a_e = QComboBox()
        self.a_e.addItem("Semua entitas", None)
        for e in ("user", "patient", "doctor", "schedule", "visit", "medical_record", "medicine", "prescription", "invoice", "settings", "database"):
            self.a_e.addItem(e, e)
        for lbl, wd in (("Dari", self.a_f), ("Sampai", self.a_t), ("Entitas", self.a_e)):
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(W.muted(lbl))
            col.addWidget(wd)
            bar.addLayout(col)
        bar.addStretch(1)
        al.addLayout(bar)
        self.a_table = W.DataTable(["Waktu", "Pengguna", "Aksi", "Entitas", "Detail"], page_size=14, searchable=False, min_height=380)
        al.addWidget(self.a_table)
        self.tabs.addTab(aw, "Audit Log")
        for sig in (self.a_f.dateChanged, self.a_t.dateChanged, self.a_e.currentIndexChanged):
            sig.connect(self.load_audit)
        self.body.addStretch(1)

    def refresh(self):
        s = settings_service.get_settings(self.conn, self.actor)
        self.form.set_values({**s, "consultation_fee": int(s["consultation_fee"]), "default_min_stock": int(s["default_min_stock"]),
                              "expiry_warning_days": int(s["expiry_warning_days"])})
        self.load_backups()
        self.load_audit()

    def save(self):
        v = self.form.values()
        ok, _ = self.run(settings_service.update_settings, self.conn, self.actor, **v, success="Pengaturan disimpan.")
        if ok:
            self.refresh()

    def load_backups(self):
        bk = settings_service.list_backups(self.conn, self.actor)
        self.b_table.set_data([[b["name"], b["size_kb"], datetime.fromtimestamp(b["modified"]).strftime("%d-%m-%Y %H:%M")] for b in bk],
                              [b["path"] for b in bk])

    def backup(self):
        ok, path = self.run(settings_service.backup_database, self.conn, self.actor)
        if ok:
            self.ctx.toast(f"Backup dibuat: {path.name}")
            self.load_backups()
            self.load_audit()

    def _restore(self, fn, *args):
        if not W.confirm(self, "Database saat ini akan DIGANTI. Backup pengaman dibuat otomatis. Anda mungkin perlu login ulang. Lanjutkan?",
                         ok_text="Ya, pulihkan", danger=True):
            return
        ok, _ = self.run(fn, self.conn, self.actor, *args, success="Database berhasil dipulihkan.")
        if ok:
            W.show_info(self, "Database berhasil dipulihkan.")
            self.refresh()

    def restore_selected(self):
        path = self.b_table.current_payload()
        if not path:
            self.error("Pilih file backup pada tabel terlebih dahulu.")
            return
        self._restore(settings_service.restore_database, path)

    def restore_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Pilih file backup", "", "Database (*.db *.sqlite *.sqlite3)")
        if path:
            self._restore(settings_service.restore_database, path)

    def check(self):
        ok, r = self.run(settings_service.check_integrity, self.conn, self.actor)
        if ok:
            if r["integrity"] == "ok" and r["foreign_key_violations"] == 0:
                W.show_info(self, f"Database sehat. Versi skema: {r['schema_version']}.", "Integritas Database")
            else:
                self.error(f"Masalah ditemukan: {r}")

    def load_audit(self, *_):
        logs = settings_service.audit_logs(self.conn, self.actor, py_date(self.a_f.date()).isoformat(), py_date(self.a_t.date()).isoformat(),
                                           self.a_e.currentData())
        self.a_table.set_data([[fmt_datetime(l["created_at"]), l["username"] or "-", l["action"],
                                f"{l['entity']} #{l['entity_id']}" if l["entity_id"] else l["entity"], l["detail"] or "-"] for l in logs])
