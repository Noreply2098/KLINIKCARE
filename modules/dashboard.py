"""Dashboard yang berbeda untuk setiap role."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

import config
from components import charts, widgets as W
from modules.base import BasePage
from services import dashboard_service
from utils.formatting import rupiah
from utils.timeutil import fmt_date, fmt_datetime

QUEUE_COLS = ["Antrean", "Pasien", "No. RM", "Dokter", "Status", "Keluhan"]


def queue_rows(rows):
    from components.theme import VISIT_TONES
    return [[r["queue_no"], r["patient_name"], r["medical_record_no"], r["doctor_name"],
             (config.VISIT_LABELS[r["status"]], VISIT_TONES[r["status"]]), r["complaint"]] for r in rows]


class DashboardPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        role = ctx.actor["role"]
        self.header = W.PageHeader(f"Dashboard {config.ROLE_LABELS[role]}", "", "layout-dashboard")
        self.body.addWidget(self.header)
        self.content = QVBoxLayout()
        self.content.setSpacing(14)
        self.body.addLayout(self.content)
        self.body.addStretch(1)

    def _cards(self, items, cols=4):
        grid = QGridLayout()
        grid.setSpacing(12)
        for i, (label, value, hint, tone) in enumerate(items):
            grid.addWidget(W.StatCard(label, value, hint, tone), i // cols, i % cols)
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        self.content.addLayout(grid)

    def _chart_card(self, title, chart):
        card = W.Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.addWidget(W.section(title))
        lay.addWidget(chart)
        return card

    def _alerts_widget(self, a):
        card = W.Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.addWidget(W.section("Peringatan Stok Obat"))
        n = 0
        for key, text, tone in (("expired", "Kedaluwarsa", "danger"), ("low_stock", "Stok menipis", "warning"),
                                ("near_expiry", "Segera kedaluwarsa", "warning")):
            for m in a[key]:
                n += 1
                detail = (f"{m['stock']} {m['unit']} (min {m['min_stock']})" if key == "low_stock"
                          else f"exp {fmt_date(m['expiry_date'])}")
                lb = QLabel(f"<b style='color:{'#B91C1C' if tone == 'danger' else '#B45309'}'>{text}</b> &nbsp;{W.esc(m['name'])} - {detail}")
                lb.setTextFormat(Qt.RichText)
                lb.setWordWrap(True)
                lay.addWidget(lb)
        if not n:
            lay.addWidget(W.muted("Tidak ada peringatan stok."))
        lay.addStretch(1)
        return card

    def _activity(self, rows, title):
        card = W.Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.addWidget(W.section(title))
        if not rows:
            lay.addWidget(W.muted("Belum ada aktivitas."))
        for r in rows:
            lb = QLabel(f"<span style='color:#64748B'>{fmt_datetime(r['created_at'])}</span> &nbsp;<b>{W.esc(r.get('username') or 'sistem')}</b>"
                        f" &nbsp;{W.esc(r['detail'] or r['action'])}")
            lb.setTextFormat(Qt.RichText)
            lb.setWordWrap(True)
            lay.addWidget(lb)
        return card

    def _queue_card(self, rows):
        card = W.Card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.addWidget(W.section("Antrean Hari Ini"))
        t = W.DataTable(QUEUE_COLS, page_size=8, searchable=False, min_height=200)
        t.set_data(queue_rows(rows))
        lay.addWidget(t)
        return card

    def refresh(self):
        W.clear_layout(self.content)
        d = dashboard_service.get_dashboard(self.conn, self.actor)
        role = self.actor["role"]
        self.header.sub.setText(f"Ringkasan operasional - {fmt_date(d['today'])}")
        if role == "doctor":
            self._cards([("Antrean Hari Ini", d["visits_today"], "kunjungan", "primary"),
                         ("Menunggu", d["waiting"], "belum diperiksa", "warning"),
                         ("Sedang Diperiksa", d["in_progress"], "pasien", "navy"),
                         ("Selesai Diperiksa", d["examined_today"], "hari ini", "success"),
                         ("Pasien Saya", d["my_patients"], f"{d['upcoming']} kunjungan mendatang", "primary"),
                         ("Resep Dibuat", d["rx_count"], "total", "navy")], cols=3)
            row = QHBoxLayout()
            row.addWidget(self._chart_card("Grafik Kunjungan Saya (14 hari)", charts.line_chart(d["chart_visits"])), 3)
            sched = W.Card()
            sl = QVBoxLayout(sched)
            sl.setContentsMargins(14, 10, 14, 12)
            sl.addWidget(W.section("Jadwal Praktik Hari Ini"))
            if d["schedule_today"]:
                for s in d["schedule_today"]:
                    sl.addWidget(QLabel(f"<b>{s['start_time']} - {s['end_time']}</b> WIB"))
            else:
                sl.addWidget(W.muted("Tidak ada jadwal praktik hari ini."))
            b = W.button("Buka Antrean Saya", "primary", "clipboard-list")
            b.clicked.connect(lambda: self.ctx.navigate("queue_own"))
            sl.addStretch(1)
            sl.addWidget(b)
            row.addWidget(sched, 2)
            self.content.addLayout(row)
            self.content.addWidget(self._queue_card(d["queue"]))
            self.content.addWidget(self._activity(d["activity"], "Aktivitas Terbaru Saya"))
            return
        a = d["alerts"]
        n_alert = len(a["low_stock"]) + len(a["expired"]) + len(a["near_expiry"])
        self._cards([("Total Pasien Aktif", d["total_patients"], "terdaftar", "primary"),
                     ("Dokter Aktif", d["total_doctors"], "praktik", "navy"),
                     ("Kunjungan Hari Ini", d["visits_today"], f"{d['waiting']} menunggu", "success"),
                     ("Pendapatan Hari Ini", rupiah(d["revenue_today"]), "pembayaran diterima", "success"),
                     ("Pendapatan Bulan Ini", rupiah(d["revenue_month"]), "akumulasi bulan berjalan", "primary"),
                     ("Tagihan Belum Lunas", rupiah(d["outstanding"]), f"{d['unpaid_count']} tagihan", "danger"),
                     ("Resep Menunggu", d["pending_rx"], "belum diserahkan penuh", "warning"),
                     ("Peringatan Stok", n_alert, f"{len(a['low_stock'])} menipis, {len(a['expired'])} kedaluwarsa", "warning")])
        row = QHBoxLayout()
        row.addWidget(self._chart_card("Grafik Kunjungan (14 hari)", charts.line_chart(d["chart_visits"])), 1)
        row.addWidget(self._chart_card("Grafik Pendapatan (14 hari)", charts.bar_chart(d["chart_revenue"])), 1)
        self.content.addLayout(row)
        self.content.addWidget(self._queue_card(d["queue"]))
        row2 = QHBoxLayout()
        row2.addWidget(self._alerts_widget(a), 1)
        row2.addWidget(self._activity(d["activity"], "Aktivitas Terbaru" + (" (seluruh sistem)" if role == "admin" else " Saya")), 1)
        self.content.addLayout(row2)
