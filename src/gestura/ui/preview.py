"""Camera preview with the tracked hand skeleton drawn on top (vector overlay, crisp at any window size)."""

from __future__ import annotations

from typing import override

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from gestura.domain.hand import FINGERTIPS, HAND_CONNECTIONS, Hand, Landmark
from gestura.ui import theme

_FINGERTIPS = frozenset(FINGERTIPS)


class PreviewWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image: QImage | None = None
        self._hands: tuple[Hand, ...] = ()
        self._placeholder = "Press Start to turn on the camera"
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def show_frame(self, image: QImage, hands: tuple[Hand, ...]) -> None:
        self._image, self._hands = image, hands
        self.update()

    def show_message(self, text: str) -> None:
        self._image, self._hands, self._placeholder = None, (), text
        self.update()

    # ------------------------------------------------------------------------------------------------ painting
    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor(theme.SURFACE))
        if self._image is None:
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(QFont(theme.FONT_FAMILY.split(",")[0], 12))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._placeholder)
            return
        target = self._fit(self._image.width(), self._image.height())
        painter.drawImage(target, self._image)
        for hand in self._hands:
            self._draw_hand(painter, hand, target)

    def _fit(self, width: int, height: int) -> QRectF:
        """Largest rectangle with the image's aspect ratio, centred in the widget (letterboxing)."""
        scale = min(self.width() / width, self.height() / height)
        w, h = width * scale, height * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    @staticmethod
    def _draw_hand(painter: QPainter, hand: Hand, target: QRectF) -> None:
        color = theme.HAND_COLORS[hand.handedness]
        points = [
            QPointF(target.x() + float(x) * target.width(), target.y() + float(y) * target.height())
            for x, y in hand.landmarks[:, :2]
        ]
        unit = max(target.width() / 640.0, 0.75)  # stroke sizes follow the preview size

        painter.setPen(QPen(color, 3.0 * unit, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for a, b in HAND_CONNECTIONS:
            painter.drawLine(points[a], points[b])

        painter.setPen(QPen(QColor(theme.BG), 1.5 * unit))
        painter.setBrush(color)
        for index, point in enumerate(points):
            radius = (5.5 if index in _FINGERTIPS else 3.5) * unit
            painter.drawEllipse(point, radius, radius)

        PreviewWidget._draw_label(painter, f"{hand.handedness} · {hand.score:.0%}", points[Landmark.WRIST], color, unit)

    @staticmethod
    def _draw_label(painter: QPainter, text: str, anchor: QPointF, color: QColor, unit: float) -> None:
        font = QFont(theme.FONT_FAMILY.split(",")[0], max(8, round(9 * unit)))
        font.setBold(True)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        pad = 6 * unit
        box = QRectF(0, 0, metrics.horizontalAdvance(text) + 2 * pad, metrics.height() + pad)
        box.moveCenter(anchor + QPointF(0, 22 * unit))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        painter.setPen(QColor(theme.BG))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
