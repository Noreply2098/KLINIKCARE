"""Jadwal dokter: tampilan mingguan dan pengelolaan (admin)."""
from PySide6.QtWidgets import QHBoxLayout

from components import widgets as W
from components.forms import F, FormDialog
from config import DAY_NAMES
from modules.base import BasePage
from services import doctor_service

TIMES = [f"{h:02d}:{m:02d}" for h in range(0, 24) for m in (0, 30)]


class SchedulesPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.manage = ctx.can("schedules.manage")
        own = not self.manage and not ctx.can("schedules.view_all")
        self.body.addWidget(W.PageHeader("Jadwal Saya" if own else "Jadwal Dokter", "Tampilan jadwal praktik mingguan", "calendar-days"))
        self.body.addWidget(W.section("Jadwal Mingguan"))
        self.grid = W.DataTable(["Dokter"] + DAY_NAMES, page_size=10, searchable=False, min_height=150)
        self.body.addWidget(self.grid)
        if self.manage:
            self.body.addWidget(W.section("Kelola Jadwal"))
            bar = QHBoxLayout()
            self.add_btn = W.button("Tambah Jadwal", "primary", "calendar-days")
            self.edit_btn = W.button("Ubah Jadwal")
            self.toggle_btn = W.button("Nonaktifkan")
            for b in (self.add_btn, self.edit_btn, self.toggle_btn):
                bar.addWidget(b)
            bar.addStretch(1)
            self.body.addLayout(bar)
            self.table = W.DataTable(["Dokter", "Hari", "Mulai", "Selesai", "Status"], page_size=8, min_height=240)
            self.body.addWidget(self.table)
            self.add_btn.clicked.connect(self.add)
            self.edit_btn.clicked.connect(self.edit)
            self.toggle_btn.clicked.connect(self.toggle)
            self.table.selectionChanged.connect(self._sel)
        self.body.addStretch(1)
        self._items = {}

    def refresh(self):
        schedules = doctor_service.list_schedules(self.conn, self.actor)
        active = doctor_service.weekly_grid([s for s in schedules if s["is_active"]])
        rows = []
        for doc in dict.fromkeys(s["doctor_name"] for s in schedules):
            rows.append([doc] + [", ".join(f"{s['start_time']}-{s['end_time']}" for s in active[i] if s["doctor_name"] == doc) or "-"
                                 for i in range(7)])
        self.grid.set_data(rows)
        if self.manage:
            self._items = {s["id"]: s for s in schedules}
            self.table.set_data([[s["doctor_name"], DAY_NAMES[s["day_of_week"]], s["start_time"], s["end_time"],
                                  ("Aktif", "success") if s["is_active"] else ("Nonaktif", "muted")] for s in schedules],
                                [s["id"] for s in schedules])
            self._sel()

    def _current(self):
        return self._items.get(self.table.current_payload())

    def _sel(self):
        s = self._current()
        self.edit_btn.setEnabled(bool(s))
        self.toggle_btn.setEnabled(bool(s))
        if s:
            self.toggle_btn.setText("Nonaktifkan" if s["is_active"] else "Aktifkan")

    def _fields(self, with_doctor):
        f = []
        if with_doctor:
            docs = doctor_service.list_doctors(self.conn, self.actor)
            f.append(F("doctor_id", "Dokter *", "combo", options=[(d["id"], d["full_name"]) for d in docs], span=2))
        f += [F("day_of_week", "Hari *", "combo", options=list(enumerate(DAY_NAMES)), span=2),
              F("start_time", "Jam mulai *", "combo", options=[(t, t) for t in TIMES], default="08:00"),
              F("end_time", "Jam selesai *", "combo", options=[(t, t) for t in TIMES], default="12:00")]
        return f

    def add(self):
        def submit(v):
            doctor_service.add_schedule(self.conn, self.actor, v["doctor_id"], v["day_of_week"], v["start_time"], v["end_time"])
        if FormDialog(self, "Tambah Jadwal Praktik", self._fields(True), submit, columns=2, width=480).exec():
            self.ctx.toast("Jadwal berhasil ditambahkan.")
            self.refresh()

    def edit(self):
        s = self._current()
        if not s:
            return

        def submit(v):
            doctor_service.update_schedule(self.conn, self.actor, s["id"], v["day_of_week"], v["start_time"], v["end_time"])
        if FormDialog(self, f"Ubah Jadwal - {s['doctor_name']}", self._fields(False), submit, "Simpan Perubahan", columns=2,
                      width=480, initial=s).exec():
            self.ctx.toast("Jadwal diperbarui.")
            self.refresh()

    def toggle(self):
        s = self._current()
        if not s:
            return
        target = not s["is_active"]
        if not target and not W.confirm(self, "Nonaktifkan jadwal ini? Pendaftaran baru pada jadwal ini tidak dapat dilakukan.", danger=True):
            return
        ok, _ = self.run(doctor_service.set_schedule_active, self.conn, self.actor, s["id"], target,
                         success="Jadwal diaktifkan." if target else "Jadwal dinonaktifkan.")
        if ok:
            self.refresh()
