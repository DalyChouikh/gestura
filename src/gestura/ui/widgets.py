"""Small reusable widgets shared by the windows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from gestura.ui import theme


def styled[W: QWidget](widget: W, object_name: str) -> W:
    """Give ``widget`` the object name its stylesheet rule targets, and return it (for inline construction)."""
    widget.setObjectName(object_name)
    return widget


def repolish(widget: QWidget) -> None:
    """Re-apply the stylesheet after a dynamic property used in a selector changed."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class Card(QFrame):
    """Rounded surface with an optional uppercase title; children go into ``body``."""

    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 16)
        self.body.setSpacing(10)
        if title:
            label = QLabel(title.upper())
            label.setObjectName("cardTitle")
            self.body.addWidget(label)


class StatTile(Card):
    """A titled number with its unit, e.g. ``FPS 29.8``."""

    EMPTY = "–"

    def __init__(self, title: str, unit: str = "", parent: QWidget | None = None) -> None:
        super().__init__(title, parent)
        self.body.setSpacing(2)
        row = QHBoxLayout()
        row.setSpacing(6)
        self._value = QLabel(self.EMPTY)
        self._value.setObjectName("statValue")
        row.addWidget(self._value, 0, Qt.AlignmentFlag.AlignBottom)
        if unit:
            unit_label = QLabel(unit)
            unit_label.setObjectName("statUnit")
            row.addWidget(unit_label, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        self.body.addLayout(row)

    def set_value(self, text: str) -> None:
        if self._value.text() != text:  # avoid needless relayouts
            self._value.setText(text)


class StatusPill(QLabel):
    """Coloured state badge. States: idle, busy, live, error (styled in ``theme.STYLESHEET``)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pill")
        self.setFixedHeight(26)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_state(self, state: str, text: str) -> None:
        self.setText(text)
        self.setProperty("state", state)
        repolish(self)


def app_icon() -> QIcon:
    """Generated icon (no binary asset to ship): accent rounded square with a white 'G'."""
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.ACCENT))
        painter.drawRoundedRect(0, 0, size, size, size * 0.24, size * 0.24)
        font = QFont(theme.FONT_FAMILY.split(",")[0])
        font.setPixelSize(int(size * 0.62))
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#ffffff"))
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "G")
        painter.end()
        icon.addPixmap(pixmap)
    return icon
