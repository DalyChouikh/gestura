"""Camera preview with vector overlays: hand skeleton, active region, cursor anchor and a status HUD (mode, held
pose, last action)."""

from __future__ import annotations

from typing import override

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from gestura.application.gesture_control import ControlState, ControlStatus
from gestura.domain.gestures import Pose
from gestura.domain.hand import FINGERTIPS, HAND_CONNECTIONS, Hand, Landmark
from gestura.domain.ports import MouseButton
from gestura.ui import theme
from gestura.ui.gesture_guide import hold_title

_FINGERTIPS = frozenset(FINGERTIPS)
_RADIUS = 14.0
_BASE_WIDTH = 640.0  # stroke sizes are designed for a 640 px wide preview and scaled from there

Region = tuple[float, float, float, float]


def _font(size: float, *, bold: bool = False, family: str = theme.FONT_FAMILY) -> QFont:
    font = QFont()
    font.setFamilies([f.strip() for f in family.split(",")])
    font.setPointSizeF(size)
    font.setBold(bold)
    return font


class PreviewWidget(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image: QImage | None = None
        self._hands: tuple[Hand, ...] = ()
        self._control: ControlStatus | None = None
        self._region: Region | None = None
        self._hotkey = ""
        self._placeholder = "Press Start to turn on the camera"
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def set_overlay_options(self, region: Region, hotkey: str) -> None:
        self._region, self._hotkey = region, hotkey
        self.update()

    def show_frame(self, image: QImage, hands: tuple[Hand, ...], control: ControlStatus) -> None:
        self._image, self._hands, self._control = image, hands, control
        self.update()

    def show_message(self, text: str) -> None:
        self._image, self._hands, self._control, self._placeholder = None, (), None, text
        self.update()

    # ------------------------------------------------------------------------------------------------ painting
    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor(theme.BG))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.SURFACE_HI))
        painter.drawRoundedRect(QRectF(self.rect()), _RADIUS, _RADIUS)
        if self._image is None:
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(_font(14, family=theme.DISPLAY_FAMILY))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._placeholder)
            return
        target = self._fit(self._image.width(), self._image.height())
        unit = max(target.width() / _BASE_WIDTH, 0.75)
        frame = QPainterPath()
        frame.addRoundedRect(target, _RADIUS, _RADIUS)
        painter.setClipPath(frame)
        painter.drawImage(target, self._image)
        painter.setClipping(False)
        control = self._control
        if control is not None and control.state is not ControlState.DISABLED and self._region is not None:
            self._draw_region(painter, self._region, target, unit, armed=control.state is ControlState.MOUSE)
        for hand in self._hands:
            self._draw_hand(painter, hand, target, unit)
        if control is not None:
            if control.anchor is not None and control.state is ControlState.MOUSE:
                self._draw_anchor(painter, self._to_widget(control.anchor, target), unit, control.button)
            self._draw_hud(painter, target, unit, control)

    def _fit(self, width: int, height: int) -> QRectF:
        """Largest rectangle with the image's aspect ratio, centred in the widget (letterboxing)."""
        scale = min(self.width() / width, self.height() / height)
        w, h = width * scale, height * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    @staticmethod
    def _to_widget(point: tuple[float, float], target: QRectF) -> QPointF:
        return QPointF(target.x() + point[0] * target.width(), target.y() + point[1] * target.height())

    def _draw_region(self, painter: QPainter, region: Region, target: QRectF, unit: float, *, armed: bool) -> None:
        left, top, right, bottom = region
        rect = QRectF(self._to_widget((left, top), target), self._to_widget((right, bottom), target))
        color = QColor(theme.ACCENT if armed else theme.MUTED)
        color.setAlpha(200)
        painter.setPen(QPen(color, 1.5 * unit, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 8 * unit, 8 * unit)

    def _draw_hand(self, painter: QPainter, hand: Hand, target: QRectF, unit: float) -> None:
        color = theme.HAND_COLORS[hand.handedness]
        points = [self._to_widget((float(x), float(y)), target) for x, y in hand.landmarks[:, :2]]
        painter.setPen(QPen(color, 3.0 * unit, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for a, b in HAND_CONNECTIONS:
            painter.drawLine(points[a], points[b])
        painter.setPen(QPen(QColor(theme.BG), 1.5 * unit))
        painter.setBrush(color)
        for index, point in enumerate(points):
            radius = (5.5 if index in _FINGERTIPS else 3.5) * unit
            painter.drawEllipse(point, radius, radius)
        self._draw_pill(painter, f"{hand.handedness} · {hand.score:.0%}", points[Landmark.WRIST], color, unit)

    @staticmethod
    def _draw_anchor(painter: QPainter, center: QPointF, unit: float, button: MouseButton | None) -> None:
        color = QColor(theme.DANGER if button is not None else theme.ACCENT)
        painter.setPen(QPen(color, 3 * unit))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, 11 * unit, 11 * unit)
        if button is not None:
            painter.setBrush(color)
            painter.drawEllipse(center, 4 * unit, 4 * unit)

    def _draw_hud(self, painter: QPainter, target: QRectF, unit: float, control: ControlStatus) -> None:
        title, detail, color = self._hud_text(control)
        pad = 10 * unit
        box = QRectF(target.x() + pad, target.y() + pad, 250 * unit, (64 if detail else 40) * unit)
        background = QColor(theme.SURFACE)
        background.setAlpha(240)
        painter.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
        painter.setBrush(background)
        painter.drawRoundedRect(box, 10 * unit, 10 * unit)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QPointF(box.x() + 16 * unit, box.y() + 20 * unit), 5 * unit, 5 * unit)
        painter.setPen(QColor(theme.TEXT))
        painter.setFont(_font(10 * unit, bold=True))
        painter.drawText(QRectF(box.x() + 28 * unit, box.y() + 8 * unit, box.width(), 24 * unit), title)
        if detail:
            painter.setPen(QColor(theme.MUTED))
            painter.setFont(_font(8.5 * unit))
            painter.drawText(QRectF(box.x() + 14 * unit, box.y() + 34 * unit, box.width(), 22 * unit), detail)
        if control.hold_progress > 0:
            bar = QRectF(box.x() + 14 * unit, box.bottom() - 9 * unit, box.width() - 28 * unit, 4 * unit)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.SURFACE_HI))
            painter.drawRoundedRect(bar, 2 * unit, 2 * unit)
            painter.setBrush(QColor(theme.WARNING))
            filled = QRectF(bar.x(), bar.y(), bar.width() * min(control.hold_progress, 1.0), bar.height())
            painter.drawRoundedRect(filled, 2 * unit, 2 * unit)

    def _hud_text(self, control: ControlStatus) -> tuple[str, str, str]:
        if control.state is ControlState.DISABLED:
            return "Gestures off", f"Press {self._hotkey} or the Gestures button", theme.MUTED
        if control.hold_progress > 0 and control.hold_goal is not None:
            return hold_title(control.state, control.hold_goal), "Keep holding", theme.WARNING
        pose = control.pose.label if control.pose is not Pose.NONE else ""
        if control.state is ControlState.SLEEPING:
            return "Sleeping", "Hold an open palm to wake", theme.WARNING
        held = f"{control.button.value.capitalize()} button held" if control.button is not None else ""
        detail = control.action or held or pose
        if control.state is ControlState.SWIPE:
            return "Swipe mode", detail or "Swipe pointing · open palm: mouse · fist: sleep", theme.ACCENT
        return "Mouse mode", detail or "Open palm: swipe mode · fist: sleep", theme.SUCCESS

    @staticmethod
    def _draw_pill(painter: QPainter, text: str, anchor: QPointF, color: QColor, unit: float) -> None:
        painter.setFont(_font(max(7.0, 8 * unit), bold=True))
        metrics = painter.fontMetrics()
        pad = 6 * unit
        box = QRectF(0, 0, metrics.horizontalAdvance(text) + 2 * pad, metrics.height() + pad)
        box.moveCenter(anchor + QPointF(0, 22 * unit))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        painter.setPen(QColor(theme.BG))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
