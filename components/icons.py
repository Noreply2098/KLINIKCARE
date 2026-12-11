"""Ikon Lucide (SVG) -> QIcon, dengan warna dapat diubah."""
from functools import lru_cache

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

import config

ICON_DIR = config.ASSETS_DIR / "icons"


@lru_cache(maxsize=256)
def pixmap(name: str, color: str = "#FFFFFF", size: int = 20) -> QPixmap:
    path = ICON_DIR / f"{name}.svg"
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    if path.exists():
        svg = path.read_text(encoding="utf-8").replace("currentColor", color)
        renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
        p = QPainter(pm)
        renderer.render(p)
        p.end()
    pm.setDevicePixelRatio(2)
    return pm


def icon(name: str, color: str = "#FFFFFF", size: int = 20) -> QIcon:
    return QIcon(pixmap(name, color, size))
