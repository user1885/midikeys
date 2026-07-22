"""Application and tray icon drawn in code without external files."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap

ACTIVE = QColor("#2fbf5b")    # translation enabled
IDLE = QColor("#5a6270")      # connected but disabled
OFFLINE = QColor("#8a8f98")   # device is not connected


def _draw(size: int, accent: QColor) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Body.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(accent)
    radius = size * 0.18
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)

    # White keys.
    margin = size * 0.16
    keyboard = QRectF(margin, margin * 1.4, size - 2 * margin, size - margin * 2.6)
    painter.setBrush(QColor("#f5f6f8"))
    painter.drawRoundedRect(keyboard, size * 0.06, size * 0.06)

    white_width = keyboard.width() / 4
    painter.setPen(accent.darker(140))
    for index in range(1, 4):
        x = keyboard.left() + white_width * index
        painter.drawLine(int(x), int(keyboard.top()), int(x), int(keyboard.bottom()))

    # Black keys.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2b2f36"))
    black_width = white_width * 0.5
    black_height = keyboard.height() * 0.58
    for index in (1, 2, 3):
        if index == 2:  # Gap between groups, like on a real keyboard.
            continue
        x = keyboard.left() + white_width * index - black_width / 2
        painter.drawRect(QRectF(x, keyboard.top(), black_width, black_height))

    painter.end()
    return pixmap


def app_icon(accent: QColor = ACTIVE) -> QIcon:
    """Icon in the requested color and multiple sizes, for tray and taskbar."""
    icon = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128):
        icon.addPixmap(_draw(size, accent))
    return icon