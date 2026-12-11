"""Widget bersama: header, kartu, tabel, dialog pesan, toast."""
import html

from PySide6.QtCore import QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import config
from components import icons
from components.theme import TONE_BORDER, TONES
from core.errors import AppError


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def button(text, variant=None, icon_name=None, tooltip=None) -> QPushButton:
    b = QPushButton(text)
    if variant:
        b.setProperty("variant", variant)
    if icon_name:
        b.setIcon(icons.icon(icon_name, "#FFFFFF" if variant in ("primary", "success") else "#0F172A", 18))
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def label(text="", object_name=None, wrap=True, rich=False) -> QLabel:
    lb = QLabel(text)
    if object_name:
        lb.setObjectName(object_name)
    lb.setWordWrap(wrap)
    if rich:
        lb.setTextFormat(Qt.RichText)
    return lb


def section(text) -> QLabel:
    return label(text, "sectionTitle", wrap=False)


def muted(text) -> QLabel:
    return label(text, "muted")


def esc(text) -> str:
    return html.escape(str(text if text is not None else "-"))


class PageHeader(QWidget):
    def __init__(self, title, subtitle="", icon_name="layout-dashboard"):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 6)
        box = QFrame()
        box.setObjectName("iconBox")
        box.setFixedSize(44, 44)
        bl = QHBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(icon_name, config.COLORS["primary"], 22))
        ic.setAlignment(Qt.AlignCenter)
        bl.addWidget(ic)
        lay.addWidget(box)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.title = QLabel(title)
        self.title.setObjectName("pageTitle")
        self.sub = QLabel(subtitle)
        self.sub.setObjectName("pageSub")
        col.addWidget(self.title)
        col.addWidget(self.sub)
        lay.addLayout(col, 1)
        self.actions = QHBoxLayout()
        lay.addLayout(self.actions)


class Card(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")


class StatCard(Card):
    def __init__(self, label_text, value="0", hint="", tone="primary"):
        super().__init__()
        self.setStyleSheet(f"QFrame#card {{ border-top: 3px solid {TONE_BORDER.get(tone, TONE_BORDER['primary'])}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        self.l = QLabel(label_text.upper())
        self.l.setObjectName("statLabel")
        self.v = QLabel(str(value))
        self.v.setObjectName("statValue")
        self.h = QLabel(hint)
        self.h.setObjectName("statHint")
        self.h.setWordWrap(True)
        for w in (self.l, self.v, self.h):
            lay.addWidget(w)


class Toast(QLabel):
    """Notifikasi singkat di sudut kanan bawah jendela."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text, kind="success"):
        bg = {"success": config.COLORS["success"], "warning": config.COLORS["warning"], "error": config.COLORS["danger"]}.get(kind)
        self.setStyleSheet(f"background:{bg}; color:#fff; border-radius:10px; padding:12px 18px; font-weight:600;")
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        self.move(p.width() - self.width() - 24, p.height() - self.height() - 24)
        self.raise_()
        self.show()
        self._timer.start(3500)


# ---------- dialog pesan (semua lewat sini agar mudah diuji) ----------
def _box(parent, icon, title, text, buttons):
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    for label_text, role in buttons:
        box.addButton(label_text, role)
    box.exec()
    return box


def show_error(parent, message):
    _box(parent, QMessageBox.Warning, "Tidak dapat diproses", message, [("Tutup", QMessageBox.AcceptRole)])


def show_info(parent, message, title="Informasi"):
    _box(parent, QMessageBox.Information, title, message, [("OK", QMessageBox.AcceptRole)])


def confirm(parent, message, ok_text="Ya, lanjutkan", danger=False) -> bool:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
    box.setWindowTitle("Konfirmasi")
    box.setText(message)
    yes = box.addButton(ok_text, QMessageBox.AcceptRole)
    box.addButton("Batal", QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is yes


def run(parent, fn, *args, success=None, toast=None, **kwargs):
    """Jalankan operasi service. Kesalahan aplikasi ditampilkan sebagai pesan; mengembalikan (ok, hasil)."""
    try:
        result = fn(*args, **kwargs)
    except AppError as exc:
        show_error(parent, str(exc))
        return False, None
    if success and toast:
        toast(success)
    return True, result


# ---------- tabel ----------
def _cell(value):
    tone = None
    if isinstance(value, tuple):
        value, tone = value
    item = QTableWidgetItem("-" if value is None or value == "" else str(value))
    if tone in TONES:
        fg, bg = TONES[tone]
        item.setForeground(QColor(fg))
        item.setBackground(QColor(bg))
        f = item.font()
        f.setBold(True)
        item.setFont(f)
    return item


class DataTable(QWidget):
    """Tabel dengan pencarian, pagination, dan payload per baris."""
    selectionChanged = Signal()

    def __init__(self, columns, page_size=12, searchable=True, min_height=220, stretch_col=None):
        super().__init__()
        self.columns, self.page_size = list(columns), page_size
        self._rows, self._payloads, self._view, self._page = [], [], [], 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Cari di tabel...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.setVisible(searchable)
        lay.addWidget(self.search)
        self.table = QTableWidget(0, len(self.columns))
        self.table.setHorizontalHeaderLabels(self.columns)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        # tinggi mengikuti jumlah baris per halaman agar tabel tidak melebar kosong
        self.table.setMaximumHeight(48 + page_size * 32 + 8)
        self.table.setMinimumHeight(min(min_height, 48 + page_size * 32 + 8))
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setStretchLastSection(True)
        hh.setMinimumSectionSize(60)
        self.table.itemSelectionChanged.connect(self.selectionChanged.emit)
        lay.addWidget(self.table, 1)
        pager = QHBoxLayout()
        self.info = QLabel("")
        self.info.setObjectName("muted")
        self.prev = button("‹ Sebelumnya")
        self.next = button("Berikutnya ›")
        self.prev.clicked.connect(lambda: self._go(-1))
        self.next.clicked.connect(lambda: self._go(1))
        pager.addWidget(self.info, 1)
        pager.addWidget(self.prev)
        pager.addWidget(self.next)
        lay.addLayout(pager)

    # data
    def set_data(self, rows, payloads=None, keep_selection=True):
        prev = self.current_payload() if keep_selection else None
        self._rows = [list(r) for r in rows]
        self._payloads = list(payloads) if payloads is not None else [None] * len(self._rows)
        self._filter(reselect=prev)

    def _text(self, cell):
        return str(cell[0] if isinstance(cell, tuple) else cell)

    def _filter(self, *_, reselect=None):
        q = self.search.text().strip().lower()
        self._view = [i for i, r in enumerate(self._rows) if not q or any(q in self._text(c).lower() for c in r)]
        self._page = 0
        if reselect is not None and reselect in self._payloads:
            pos = [i for i in self._view if self._payloads[i] == reselect]
            if pos:
                self._page = self._view.index(pos[0]) // self.page_size
        self._render(reselect)

    def _render(self, reselect=None):
        pages = max(1, -(-len(self._view) // self.page_size))
        self._page = min(self._page, pages - 1)
        chunk = self._view[self._page * self.page_size:(self._page + 1) * self.page_size]
        self.table.blockSignals(True)
        self.table.setRowCount(len(chunk))
        sel_row = -1
        for r, idx in enumerate(chunk):
            for c, value in enumerate(self._rows[idx]):
                self.table.setItem(r, c, _cell(value))
            if reselect is not None and self._payloads[idx] == reselect:
                sel_row = r
        self.table.blockSignals(False)
        if sel_row >= 0:
            self.table.selectRow(sel_row)
        else:
            self.table.clearSelection()
        self.table.resizeColumnsToContents()
        self.info.setText(f"{len(self._view)} data" + (f" - halaman {self._page + 1} dari {pages}" if pages > 1 else ""))
        self.prev.setEnabled(self._page > 0)
        self.next.setEnabled(self._page < pages - 1)
        self.prev.setVisible(pages > 1)
        self.next.setVisible(pages > 1)
        self.selectionChanged.emit()

    def _go(self, delta):
        self._page += delta
        self._render()

    def current_payload(self):
        r = self.table.currentRow()
        sel = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not sel:
            return None
        r = sel[0].row()
        chunk = self._view[self._page * self.page_size:(self._page + 1) * self.page_size]
        return self._payloads[chunk[r]] if 0 <= r < len(chunk) else None

    def select_payload(self, payload):
        """Pilih baris berdasarkan payload (pindah ke halaman yang memuatnya)."""
        if payload in self._payloads:
            self._filter(reselect=payload)

    def select_first(self):
        if self.table.rowCount():
            self.table.selectRow(0)

    def displayed_rows(self):
        return [[self._text(c) for c in self._rows[i]] for i in self._view]

    def total(self):
        return len(self._rows)


def tone_cell(text, tone):
    return (text, tone)
