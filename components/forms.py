"""Form generik berbasis definisi field: FormPanel (inline) dan FormDialog."""
from dataclasses import dataclass, field as dc_field
from datetime import date
from typing import Any, List, Optional

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget)

from components import widgets as W
from core.errors import AppError


@dataclass
class F:
    key: str
    label: str
    kind: str = "text"            # text, password, multiline, int, money, float, date, combo, check
    default: Any = None
    options: Optional[list] = None  # combo: [(nilai, label)]
    minimum: float = 0
    maximum: float = 1_000_000_000
    step: float = 1
    decimals: int = 1
    placeholder: str = ""
    help: str = ""
    span: int = 1                 # jumlah kolom yang ditempati
    zero_none: bool = False       # angka 0 dianggap "tidak diisi" (None)
    enabled_by: Optional[str] = None
    min_date: Optional[date] = None
    max_date: Optional[date] = None
    height: int = 70


def _qdate(d) -> QDate:
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    return QDate(d.year, d.month, d.day)


class FormPanel(QWidget):
    def __init__(self, fields: List[F], columns=2):
        super().__init__()
        self.fields = {f.key: f for f in fields}
        self.widgets = {}
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        row = col = 0
        for f in fields:
            span = min(f.span, columns)
            if col + span > columns:
                row, col = row + 1, 0
            block = QVBoxLayout()
            block.setSpacing(3)
            if f.kind != "check":
                lb = QLabel(f.label)
                lb.setObjectName("muted")
                block.addWidget(lb)
            w = self._make(f)
            self.widgets[f.key] = w
            if f.help:
                w.setToolTip(f.help)
            block.addWidget(w)
            grid.addLayout(block, row, col, 1, span)
            col += span
            if col >= columns:
                row, col = row + 1, 0
        for f in fields:
            if f.enabled_by:
                src = self.widgets[f.enabled_by]
                src.toggled.connect(lambda on, k=f.key: self.widgets[k].setEnabled(on))
                self.widgets[f.key].setEnabled(src.isChecked())

    def _make(self, f: F):
        k = f.kind
        if k in ("text", "password"):
            w = QLineEdit(str(f.default or ""))
            w.setPlaceholderText(f.placeholder)
            if k == "password":
                w.setEchoMode(QLineEdit.Password)
        elif k == "multiline":
            w = QPlainTextEdit(str(f.default or ""))
            w.setFixedHeight(f.height)
            w.setPlaceholderText(f.placeholder)
        elif k in ("int", "money"):
            w = QSpinBox()
            w.setRange(int(f.minimum), int(min(f.maximum, 2_000_000_000)))
            w.setSingleStep(int(f.step) if k == "int" else int(max(f.step, 1000)))
            w.setValue(int(f.default or 0))
            if k == "money":
                w.setPrefix("Rp ")
                w.setGroupSeparatorShown(True)
            if f.zero_none:
                w.setSpecialValueText("-")
            w.setButtonSymbols(QSpinBox.UpDownArrows)
        elif k == "float":
            w = QDoubleSpinBox()
            w.setRange(f.minimum, f.maximum)
            w.setDecimals(f.decimals)
            w.setSingleStep(f.step)
            w.setValue(float(f.default or 0))
            if f.zero_none:
                w.setSpecialValueText("-")
        elif k == "date":
            w = QDateEdit()
            w.setCalendarPopup(True)
            w.setDisplayFormat("dd-MM-yyyy")
            if f.min_date:
                w.setMinimumDate(_qdate(f.min_date))
            if f.max_date:
                w.setMaximumDate(_qdate(f.max_date))
            w.setDate(_qdate(f.default or date.today()))
        elif k == "combo":
            w = QComboBox()
            for value, text in (f.options or []):
                w.addItem(text, value)
            self._set_combo(w, f.default)
        elif k == "check":
            w = QCheckBox(f.label)
            w.setChecked(bool(f.default))
        else:
            raise ValueError(k)
        return w

    @staticmethod
    def _set_combo(w, value):
        for i in range(w.count()):
            if w.itemData(i) == value:
                w.setCurrentIndex(i)
                return

    def value(self, key):
        f, w = self.fields[key], self.widgets[key]
        k = f.kind
        if k in ("text", "password"):
            return w.text().strip()
        if k == "multiline":
            return w.toPlainText().strip()
        if k in ("int", "money", "float"):
            v = w.value()
            return None if (f.zero_none and v == w.minimum()) else v
        if k == "date":
            return w.date().toString("yyyy-MM-dd")
        if k == "combo":
            return w.currentData()
        if k == "check":
            return w.isChecked()

    def values(self) -> dict:
        return {k: self.value(k) for k in self.fields}

    def set_value(self, key, value):
        f, w = self.fields[key], self.widgets[key]
        k = f.kind
        if k in ("text", "password"):
            w.setText("" if value is None else str(value))
        elif k == "multiline":
            w.setPlainText("" if value is None else str(value))
        elif k in ("int", "money"):
            w.setValue(int(value or 0))
        elif k == "float":
            w.setValue(float(value or 0))
        elif k == "date":
            w.setDate(_qdate(value))
        elif k == "combo":
            self._set_combo(w, value)
        elif k == "check":
            w.setChecked(bool(value))

    def set_values(self, data: dict):
        for k, v in data.items():
            if k in self.fields:
                self.set_value(k, v)

    def reset(self):
        for k, f in self.fields.items():
            self.set_value(k, f.default if f.kind != "date" or f.default else date.today())


class FormDialog(QDialog):
    def __init__(self, parent, title, fields, on_submit, submit_label="Simpan", columns=2, width=640, initial=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(width if columns > 1 else min(width, 460))
        self.on_submit = on_submit
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        head = QLabel(title)
        head.setObjectName("sectionTitle")
        lay.addWidget(head)
        self.panel = FormPanel(fields, columns)
        if initial:
            self.panel.set_values(initial)
        lay.addWidget(self.panel)
        self.error = QLabel("")
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.error.hide()
        lay.addWidget(self.error)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = W.button("Batal")
        ok = W.button(submit_label, "primary")
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._submit)
        ok.setDefault(True)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def _submit(self):
        try:
            self.on_submit(self.panel.values())
        except AppError as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        self.accept()
