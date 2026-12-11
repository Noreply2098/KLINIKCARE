"""Laporan dengan filter tanggal/dokter dan ekspor CSV/PDF."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout, QLabel, QVBoxLayout

from components import widgets as W
from modules.base import BasePage
from modules.registration import date_edit, py_date
from services import doctor_service, report_service
from utils.timeutil import today


class ReportsPage(BasePage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.body.addWidget(W.PageHeader("Laporan", "Laporan operasional klinik dengan ekspor CSV dan PDF", "chart-column"))
        bar = QHBoxLayout()
        self.kind = QComboBox()
        for k in report_service.REPORTS:
            self.kind.addItem(report_service.report_title(k), k)
        self.f, self.t = date_edit(default=today().replace(day=1)), date_edit()
        self.doc = QComboBox()
        for lbl, w in (("Jenis laporan", self.kind), ("Dari", self.f), ("Sampai", self.t), ("Dokter", self.doc)):
            col = QVBoxLayout()
            col.setSpacing(3)
            col.addWidget(W.muted(lbl))
            col.addWidget(w)
            bar.addLayout(col)
        bar.addStretch(1)
        self.csv_btn = W.button("Ekspor CSV", None, "file-text")
        self.pdf_btn = W.button("Ekspor PDF", "primary", "file-text")
        bar.addWidget(self.csv_btn, 0, Qt.AlignBottom)
        bar.addWidget(self.pdf_btn, 0, Qt.AlignBottom)
        self.body.addLayout(bar)
        self.note = W.muted("")
        self.body.addWidget(self.note)
        self.cards = QHBoxLayout()
        self.body.addLayout(self.cards)
        self.table = W.DataTable([""], page_size=14, min_height=380)
        self.body.addWidget(self.table)
        self.body.addStretch(1)
        for sig in (self.kind.currentIndexChanged, self.f.dateChanged, self.t.dateChanged, self.doc.currentIndexChanged):
            sig.connect(self.load)
        self.csv_btn.clicked.connect(lambda: self.export("csv"))
        self.pdf_btn.clicked.connect(lambda: self.export("pdf"))
        self._df = None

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

    def _args(self):
        return (self.kind.currentData(), py_date(self.f.date()).isoformat(), py_date(self.t.date()).isoformat(), self.doc.currentData() or None)

    def load(self, *_):
        key, f, t, doc = self._args()
        self.note.setText("Laporan stok menampilkan kondisi stok saat ini (filter tanggal dan dokter tidak berlaku)." if key == "stock" else "")
        try:
            df, summary = report_service.generate(self.conn, self.actor, key, f, t, doc)
        except Exception as exc:
            self.error(str(exc))
            return
        self._df = df
        W.clear_layout(self.cards)
        for label, value in summary:
            self.cards.addWidget(W.StatCard(label, value, "", "primary"))
        # ganti kolom tabel sesuai laporan
        tbl = self.table.table
        self.table.columns = list(df.columns)
        tbl.setColumnCount(len(df.columns))
        tbl.setHorizontalHeaderLabels([str(c) for c in df.columns])
        rows = [[("" if v is None or v != v else (f"{int(v):,}".replace(",", ".") if "(Rp)" in c else v)) for c, v in zip(df.columns, r)]
                for r in df.itertuples(index=False)]
        self.table.set_data(rows, keep_selection=False)

    def export(self, kind):
        key, f, t, doc = self._args()
        fn = report_service.export_csv if kind == "csv" else report_service.export_pdf
        ok, data = self.run(fn, self.conn, self.actor, key, f, t, doc)
        if not ok:
            return
        name = report_service.report_title(key).lower().replace(" ", "_") + "." + kind
        path, _ = QFileDialog.getSaveFileName(self, "Simpan laporan", name, "CSV (*.csv)" if kind == "csv" else "PDF (*.pdf)")
        if path:
            with open(path, "wb") as fh:
                fh.write(data)
            self.ctx.toast(f"Laporan disimpan: {path}")
