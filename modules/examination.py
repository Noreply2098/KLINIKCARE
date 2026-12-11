"""Antrean dokter, pemeriksaan, rekam medis, dan pembuatan resep."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

import config
from components import widgets as W
from components.forms import F, FormPanel
from components.theme import RX_TONES
from modules.base import BasePage
from modules.registration import date_edit, py_date, queue_rows
from repositories import patients_repo
from services import exam_service, medicine_service, prescription_service, registration_service
from utils.timeutil import age_from, fmt_date, fmt_datetime, today


class QueuePage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Antrean Saya", "Daftar pasien yang ditugaskan kepada Anda", "clipboard-list"))
        bar = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(W.muted("Tanggal"))
        self.date = date_edit()
        col.addWidget(self.date)
        bar.addLayout(col)
        bar.addStretch(1)
        self.open_btn = W.button("Mulai Pemeriksaan", "primary", "stethoscope")
        bar.addWidget(self.open_btn, 0, Qt.AlignBottom)
        self.body.addLayout(bar)
        self.table = W.DataTable(["Antrean", "Pasien", "No. RM", "Dokter", "Tanggal", "Keluhan", "Status"], page_size=12,
                                 searchable=False, min_height=340)
        self.body.addWidget(self.table)
        self.body.addStretch(1)
        self.date.dateChanged.connect(self.refresh)
        self.table.selectionChanged.connect(self._sel)
        self.open_btn.clicked.connect(self.open_exam)

    def refresh(self, *_):
        rows = registration_service.list_queue(self.conn, self.actor, py_date(self.date.date()))
        self.table.set_data(queue_rows(rows), rows)
        self._sel()

    def _sel(self):
        v = self.table.current_payload()
        ok = bool(v) and v["status"] in ("waiting", "in_progress", "examined")
        self.open_btn.setEnabled(ok)
        if v:
            self.open_btn.setText("Mulai Pemeriksaan" if v["status"] == "waiting" else "Buka Pemeriksaan")

    def open_exam(self):
        v = self.table.current_payload()
        if not v:
            return
        if v["status"] == "waiting":
            ok, _ = self.run(exam_service.start_exam, self.conn, self.actor, v["id"], success="Pemeriksaan dimulai.")
            if not ok:
                return
        self.ctx.navigate("exam", visit_id=v["id"])


class ExamPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Pemeriksaan", "Isi rekam medis, diagnosis, tindakan, dan resep", "stethoscope"))
        row = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(W.muted("Pasien (antrean hari ini)"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(420)
        col.addWidget(self.combo)
        row.addLayout(col)
        row.addStretch(1)
        self.body.addLayout(row)
        self.info = QLabel()
        self.info.setTextFormat(Qt.RichText)
        self.info.setWordWrap(True)
        card = W.Card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 12, 16, 12)
        cl.addWidget(self.info)
        self.history_lbl = W.muted("")
        cl.addWidget(self.history_lbl)
        self.start_btn = W.button("Mulai Pemeriksaan", "primary", "stethoscope")
        self.start_btn.clicked.connect(self.start)
        cl.addWidget(self.start_btn, 0, Qt.AlignLeft)
        self.body.addWidget(card)
        # form rekam medis
        self.record_box = W.Card()
        rl = QVBoxLayout(self.record_box)
        rl.setContentsMargins(16, 12, 16, 14)
        rl.addWidget(W.section("Rekam Medis"))
        self.form = FormPanel([
            F("complaint", "Keluhan", "multiline", span=4, height=56),
            F("systolic", "Sistolik (mmHg)", "int", maximum=300, zero_none=True), F("diastolic", "Diastolik (mmHg)", "int", maximum=200, zero_none=True),
            F("temperature", "Suhu (°C)", "float", maximum=45, step=0.1, zero_none=True),
            F("weight_kg", "Berat (kg)", "float", maximum=400, step=0.5, zero_none=True),
            F("height_cm", "Tinggi (cm)", "float", maximum=260, step=0.5, zero_none=True, span=1),
            F("diagnosis", "Diagnosis *", "multiline", span=4, height=56),
            F("procedure_name", "Tindakan", span=2), F("procedure_fee", "Biaya tindakan", "money", maximum=100_000_000, step=5000, span=2),
            F("doctor_notes", "Catatan dokter", "multiline", span=4, height=56)], 4)
        rl.addWidget(self.form)
        btns = QHBoxLayout()
        self.draft_btn = W.button("Simpan Draf")
        self.finish_btn = W.button("Selesaikan Pemeriksaan", "primary", "stethoscope")
        self.correct_btn = W.button("Simpan Koreksi (tercatat di audit log)", "primary")
        for b in (self.draft_btn, self.finish_btn, self.correct_btn):
            btns.addWidget(b)
        btns.addStretch(1)
        rl.addLayout(btns)
        self.body.addWidget(self.record_box)
        # resep
        self.rx_box = W.Card()
        xl = QVBoxLayout(self.rx_box)
        xl.setContentsMargins(16, 12, 16, 14)
        xl.addWidget(W.section("Resep Obat"))
        self.rx_existing = QLabel()
        self.rx_existing.setTextFormat(Qt.RichText)
        self.rx_existing.setWordWrap(True)
        xl.addWidget(self.rx_existing)
        self.rx_new = QWidget()
        nl = QVBoxLayout(self.rx_new)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.addWidget(W.muted("Buat resep baru"))
        r1 = QHBoxLayout()
        self.med = QComboBox()
        self.med.setMinimumWidth(300)
        self.qty = QSpinBox()
        self.qty.setRange(1, 1000)
        self.qty.setValue(10)
        self.dosage = QLineEdit()
        self.dosage.setPlaceholderText("Dosis, mis. 500 mg")
        self.instr = QLineEdit()
        self.instr.setPlaceholderText("Aturan pakai, mis. 3x1 sesudah makan")
        r1.addWidget(self.med, 3)
        r1.addWidget(self.qty, 1)
        r1.addWidget(self.dosage, 2)
        r1.addWidget(self.instr, 3)
        add = W.button("Tambah")
        add.clicked.connect(self.add_item)
        r1.addWidget(add)
        nl.addLayout(r1)
        self.cart_table = W.DataTable(["Obat", "Jumlah", "Dosis", "Aturan pakai"], page_size=10, searchable=False, min_height=120)
        nl.addWidget(self.cart_table)
        r2 = QHBoxLayout()
        self.rx_notes = QLineEdit()
        self.rx_notes.setPlaceholderText("Catatan resep (opsional)")
        self.rm_btn = W.button("Hapus Item Terpilih")
        self.save_rx = W.button("Simpan Resep", "primary", "pill")
        self.rm_btn.clicked.connect(self.remove_item)
        self.save_rx.clicked.connect(self.save_prescription)
        r2.addWidget(self.rx_notes, 1)
        r2.addWidget(self.rm_btn)
        r2.addWidget(self.save_rx)
        nl.addLayout(r2)
        xl.addWidget(self.rx_new)
        self.body.addWidget(self.rx_box)
        self.body.addStretch(1)
        self.draft_btn.clicked.connect(lambda: self.save(False))
        self.finish_btn.clicked.connect(self.finish)
        self.correct_btn.clicked.connect(lambda: self.save(False, correction=True))
        self.combo.currentIndexChanged.connect(self.load_visit)
        self._visits, self._cart, self._visit, self._record = {}, [], None, None

    def refresh(self, select=None):
        rows = [r for r in registration_service.list_queue(self.conn, self.actor, today())
                if r["status"] in ("waiting", "in_progress", "examined")]
        cur = select or self.combo.currentData()
        self._visits = {r["id"]: r for r in rows}
        self.combo.blockSignals(True)
        self.combo.clear()
        for r in rows:
            self.combo.addItem(f"Antrean {r['queue_no']} - {r['patient_name']} [{config.VISIT_LABELS[r['status']]}]", r["id"])
        for i in range(self.combo.count()):
            if self.combo.itemData(i) == cur:
                self.combo.setCurrentIndex(i)
        self.combo.blockSignals(False)
        self.load_visit()

    def on_navigate(self, visit_id=None, **_):
        if visit_id:
            self.refresh(select=visit_id)

    def load_visit(self, *_):
        vid = self.combo.currentData()
        self._visit = self._visits.get(vid)
        v = self._visit
        for w in (self.record_box, self.rx_box, self.start_btn):
            w.setVisible(False)
        if not v:
            self.info.setText("<b>Tidak ada pasien yang dapat diperiksa hari ini.</b>")
            self.history_lbl.setText("")
            return
        p = patients_repo.get(self.conn, v["patient_id"])
        self.info.setText(f"<span style='font-size:16px'><b>{W.esc(v['patient_name'])}</b></span> &nbsp;"
                          f"<span style='color:#475569'>[{config.VISIT_LABELS[v['status']]}]</span><br>"
                          f"<b>No. RM:</b> {p['medical_record_no']} &nbsp; <b>Umur:</b> {age_from(p['birth_date'])} th &nbsp; "
                          f"<b>Gol. darah:</b> {p['blood_type'] or '-'} &nbsp; <b>Alergi:</b> {W.esc(p['allergies'] or '-')}<br>"
                          f"<b>Keluhan pendaftaran:</b> {W.esc(v['complaint'])}")
        hist = [h for h in exam_service.doctor_patient_records(self.conn, self.actor, v["patient_id"]) if h["visit_id"] != vid]
        self.history_lbl.setText("Riwayat sebelumnya: " + "; ".join(f"{fmt_date(h['visit_date'])}: {h['diagnosis'] or '-'}" for h in hist[:4])
                                 if hist else "Belum ada riwayat pemeriksaan sebelumnya.")
        if v["status"] == "waiting":
            self.start_btn.setVisible(True)
            return
        self._record = exam_service.get_record(self.conn, self.actor, vid)
        r = self._record or {}
        self.form.set_values({"complaint": r.get("complaint") or v["complaint"], "systolic": r.get("systolic"), "diastolic": r.get("diastolic"),
                              "temperature": r.get("temperature"), "weight_kg": r.get("weight_kg"), "height_cm": r.get("height_cm"),
                              "diagnosis": r.get("diagnosis"), "procedure_name": r.get("procedure_name"),
                              "procedure_fee": r.get("procedure_fee") or 0, "doctor_notes": r.get("doctor_notes")})
        final = bool(r.get("is_final"))
        self.draft_btn.setVisible(not final)
        self.finish_btn.setVisible(not final)
        self.correct_btn.setVisible(final)
        self.record_box.setVisible(True)
        self._cart = []
        self._render_cart()
        self._render_prescriptions()
        self.rx_box.setVisible(bool(self._record))
        self.rx_new.setVisible(v["status"] in ("in_progress", "examined"))
        if not self._record:
            self.rx_box.setVisible(True)
            self.rx_existing.setText("<span style='color:#64748B'>Simpan draf pemeriksaan terlebih dahulu untuk membuat resep.</span>")
            self.rx_new.setVisible(False)

    def start(self):
        if not self._visit:
            return
        ok, _ = self.run(exam_service.start_exam, self.conn, self.actor, self._visit["id"], success="Pemeriksaan dimulai.")
        if ok:
            self.refresh(select=self._visit["id"])

    def _fields(self):
        v = self.form.values()
        return dict(complaint=v["complaint"] or None, systolic=v["systolic"], diastolic=v["diastolic"], temperature=v["temperature"],
                    weight_kg=v["weight_kg"], height_cm=v["height_cm"], diagnosis=v["diagnosis"] or "",
                    procedure_name=v["procedure_name"] or None, procedure_fee=int(v["procedure_fee"] or 0),
                    doctor_notes=v["doctor_notes"] or None)

    def save(self, finalize, correction=False):
        if not self._visit:
            return
        ok, _ = self.run(exam_service.save_record, self.conn, self.actor, self._visit["id"], finalize=finalize, **self._fields(),
                         success="Koreksi rekam medis tersimpan." if correction else "Rekam medis disimpan.")
        if ok:
            self.refresh(select=self._visit["id"])

    def finish(self):
        if not self._visit:
            return
        if not self.form.value("diagnosis").strip():
            self.error("Diagnosis wajib diisi sebelum pemeriksaan diselesaikan.")
            return
        if W.confirm(self, "Selesaikan pemeriksaan? Tagihan akan dibuat otomatis dan rekam medis menjadi final.",
                     ok_text="Ya, selesaikan"):
            ok, _ = self.run(exam_service.save_record, self.conn, self.actor, self._visit["id"], finalize=True, **self._fields(),
                             success="Pemeriksaan selesai dan tagihan dibuat.")
            if ok:
                self.refresh(select=self._visit["id"])

    # ---------- resep ----------
    def _render_prescriptions(self):
        v = self._visit
        meds = [m for m in medicine_service.list_medicines(self.conn, self.actor, active_only=True) if not m["is_expired"]]
        self.med.clear()
        for m in meds:
            self.med.addItem(f"{m['name']} (stok {m['stock']} {m['unit']})", m["id"])
        self._med_names = {m["id"]: m["name"] for m in meds}
        html = ""
        for rx in prescription_service.list_prescriptions(self.conn, self.actor, visit_id=v["id"]):
            full = prescription_service.get_prescription(self.conn, self.actor, rx["id"])
            items = "".join(f"<li>{W.esc(d['medicine_name'])} - {d['quantity']} {W.esc(d['unit'])}; {W.esc(d['dosage'])}; "
                            f"{W.esc(d['instructions'])} (diserahkan {d['dispensed_qty']})</li>" for d in full["details"])
            html += (f"<p><b>Resep #{rx['id']}</b> - {fmt_datetime(rx['created_at'])} - <i>{config.RX_LABELS[rx['status']]}</i>"
                     f"{'<br>Catatan: ' + W.esc(rx['notes']) if rx['notes'] else ''}</p><ul>{items}</ul>")
        self.rx_existing.setText(html or "<span style='color:#64748B'>Belum ada resep untuk kunjungan ini.</span>")

    def _render_cart(self):
        self.cart_table.set_data([[c["name"], c["quantity"], c["dosage"], c["instructions"]] for c in self._cart],
                                 list(range(len(self._cart))))

    def add_item(self):
        mid = self.med.currentData()
        if mid is None:
            return
        if not self.dosage.text().strip() or not self.instr.text().strip():
            self.error("Dosis dan aturan pakai wajib diisi.")
            return
        if any(c["medicine_id"] == mid for c in self._cart):
            self.error("Obat tersebut sudah ada dalam resep.")
            return
        self._cart.append({"medicine_id": mid, "name": self._med_names[mid], "quantity": self.qty.value(),
                           "dosage": self.dosage.text().strip(), "instructions": self.instr.text().strip()})
        self.dosage.clear()
        self.instr.clear()
        self._render_cart()

    def remove_item(self):
        i = self.cart_table.current_payload()
        if i is not None:
            self._cart.pop(i)
            self._render_cart()

    def save_prescription(self):
        if not self._visit:
            return
        items = [{k: c[k] for k in ("medicine_id", "quantity", "dosage", "instructions")} for c in self._cart]
        ok, _ = self.run(prescription_service.create_prescription, self.conn, self.actor, self._visit["id"], items,
                         self.rx_notes.text(), success="Resep berhasil disimpan.")
        if ok:
            self._cart = []
            self.rx_notes.clear()
            self._render_cart()
            self._render_prescriptions()
