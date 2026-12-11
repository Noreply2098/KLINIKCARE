"""Grafik sederhana berbasis Qt Charts."""
import math

from PySide6.QtCharts import (QBarCategoryAxis, QBarSeries, QBarSet, QCategoryAxis, QChart, QChartView, QLineSeries,
                              QValueAxis, QAreaSeries)
from PySide6.QtCore import QMargins, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QToolTip

from utils.timeutil import fmt_date


def _short(points):
    return [fmt_date(p["tanggal"])[:5] for p in points]


def _base(height):
    chart = QChart()
    chart.setBackgroundBrush(QColor("#FFFFFF"))
    chart.setMargins(QMargins(4, 4, 4, 4))
    chart.legend().hide()
    chart.setBackgroundRoundness(12)
    view = QChartView(chart)
    view.setRenderHint(QPainter.Antialiasing)
    view.setMinimumHeight(height)
    view.setStyleSheet("background: transparent; border: none;")
    return chart, view


def _nice(maxv):
    """Batas atas sumbu Y yang 'rapi' dan jumlah tick."""
    maxv = max(maxv, 1)
    raw = maxv / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    top = math.ceil(maxv / step) * step
    return top, int(round(top / step)) + 1


def _y_axis(maxv, title=""):
    ax = QValueAxis()
    top, ticks = _nice(maxv)
    ax.setRange(0, top)
    ax.setLabelFormat("%d")
    ax.setTickCount(ticks)
    ax.setGridLineColor(QColor("#E2E8F0"))
    ax.setLabelsColor(QColor("#64748B"))
    if title:
        ax.setTitleText(title)
    return ax


def line_chart(points, color="#2563EB", height=240, unit="kunjungan"):
    chart, view = _base(height)
    series = QLineSeries()
    pen = QPen(QColor(color))
    pen.setWidth(3)
    series.setPen(pen)
    series.setPointsVisible(True)
    for i, p in enumerate(points):
        series.append(i, p["nilai"])
    series.hovered.connect(lambda pt, state: state and QToolTip.showText(
        QCursor.pos(), f"{fmt_date(points[int(round(pt.x()))]['tanggal'])}: {int(pt.y())} {unit}"))
    chart.addSeries(series)
    ax = QCategoryAxis()
    ax.setLabelsPosition(QCategoryAxis.AxisLabelsPositionOnValue)
    labels = _short(points)
    for i, lb in enumerate(labels):
        ax.append(lb if i % 2 == 0 else "", i)
    ax.setRange(-0.5, max(len(points) - 1, 1) + 0.5)
    ax.setGridLineVisible(False)
    ax.setLabelsColor(QColor("#64748B"))
    ay = _y_axis(max((p["nilai"] for p in points), default=0))
    chart.addAxis(ax, Qt.AlignBottom)
    chart.addAxis(ay, Qt.AlignLeft)
    series.attachAxis(ax)
    series.attachAxis(ay)
    return view


def bar_chart(points, color="#16A34A", height=240, scale=1000, unit="ribu Rp"):
    chart, view = _base(height)
    bs = QBarSet("")
    bs.setColor(QColor(color))
    bs.setBorderColor(QColor(color))
    for p in points:
        bs.append(p["nilai"] / scale)
    series = QBarSeries()
    series.append(bs)
    series.setBarWidth(0.7)
    bs.hovered.connect(lambda state, idx: state and QToolTip.showText(
        QCursor.pos(), f"{fmt_date(points[idx]['tanggal'])}: Rp {points[idx]['nilai']:,}".replace(",", ".")))
    chart.addSeries(series)
    ax = QBarCategoryAxis()
    labels = _short(points)
    ax.append([lb if i % 2 == 0 else "" for i, lb in enumerate(labels)])
    ax.setGridLineVisible(False)
    ax.setLabelsColor(QColor("#64748B"))
    ay = _y_axis(max((p["nilai"] / scale for p in points), default=0), unit)
    chart.addAxis(ax, Qt.AlignBottom)
    chart.addAxis(ay, Qt.AlignLeft)
    series.attachAxis(ax)
    series.attachAxis(ay)
    return view
