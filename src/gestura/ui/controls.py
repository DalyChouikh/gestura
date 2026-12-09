"""Custom controls for the light editorial look: a toggle switch and a segmented control, drawn with QPainter.

Both take keyboard focus (Tab), answer to the keyboard (Space toggles; Left/Right choose), show a focus ring and have
an accessible name, like the standard controls they replace.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import override

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QWidget

from gestura.ui import theme

_ANIMATION_MS = 140


def _animation(owner: QWidget) -> QVariantAnimation:
    animation = QVariantAnimation(owner)
    animation.setDuration(_ANIMATION_MS)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.valueChanged.connect(lambda _: owner.update())
    return animation


def _value(animation: QVariantAnimation, default: float) -> float:
    value = animation.currentValue()
    return float(value) if isinstance(value, (int, float)) else default


class ToggleSwitch(QAbstractButton):
    """On/off switch (a checkable button): ink track when on, knob sliding across."""

    _W, _H = 38, 22

    def __init__(self, accessible_name: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(accessible_name)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._slide = _animation(self)
        self.toggled.connect(self._animate)

    @override
    def sizeHint(self) -> QSize:
        return QSize(self._W + 4, self._H + 4)

    def _animate(self, on: bool) -> None:
        self._slide.stop()
        if not self.isVisible():
            return  # set while building the window: draw the final position, no slide

        self._slide.setStartValue(_value(self._slide, 0.0 if on else 1.0))
        self._slide.setEndValue(1.0 if on else 0.0)
        self._slide.start()

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        running = self._slide.state() == QVariantAnimation.State.Running
        on = _value(self._slide, 0.0) if running else (1.0 if self.isChecked() else 0.0)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(2, 2, self._W, self._H)
        if self.hasFocus():
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(track.adjusted(-1.5, -1.5, 1.5, 1.5), 12.5, 12.5)
        off_color, on_color = QColor(theme.BORDER_STRONG), QColor(theme.TEXT)
        if not self.isEnabled():
            on_color = QColor(theme.MUTED)
        color = QColor(
            round(off_color.red() + (on_color.red() - off_color.red()) * on),
            round(off_color.green() + (on_color.green() - off_color.green()) * on),
            round(off_color.blue() + (on_color.blue() - off_color.blue()) * on),
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(track, self._H / 2, self._H / 2)
        radius = self._H / 2 - 3
        x = track.left() + 3 + radius + on * (track.width() - 6 - 2 * radius)
        p.setBrush(QColor(theme.SURFACE))
        p.drawEllipse(QPointF(x, track.center().y()), radius, radius)


class SegmentedControl(QWidget):
    """One choice out of a few, side by side; the chosen one sits on a white pill that slides between them."""

    changed = Signal(int)

    def __init__(self, options: Sequence[str], current: int = 0, *, accessible_name: str = "") -> None:
        super().__init__()
        if not options:
            raise ValueError("a segmented control needs options")
        self._options = tuple(options)
        self._current = min(max(current, 0), len(self._options) - 1)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(accessible_name)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._font = QFont()
        self._font.setFamilies([f.strip() for f in theme.FONT_FAMILY.split(",")])
        self._font.setPointSizeF(9.5)
        self._slide = _animation(self)

    @property
    def current(self) -> int:
        return self._current

    def set_current(self, index: int) -> None:
        index = min(max(index, 0), len(self._options) - 1)
        if index == self._current:
            return
        self._slide.stop()
        if not self.isVisible():
            self._current = index
            self.changed.emit(index)
            return
        self._slide.setStartValue(float(self._current))
        self._slide.setEndValue(float(index))
        self._current = index
        self._slide.start()
        self.changed.emit(index)

    @override
    def sizeHint(self) -> QSize:
        metrics = QFontMetricsF(self._font)
        widest = max(metrics.horizontalAdvance(o) for o in self._options)
        return QSize(round((widest + 28) * len(self._options)) + 6, 32)

    @override
    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def _segment(self, index: float) -> QRectF:
        width = (self.width() - 6) / len(self._options)
        return QRectF(3 + index * width, 3, width, self.height() - 6)

    @override
    def mousePressEvent(self, event: QMouseEvent) -> None:
        width = (self.width() - 6) / len(self._options)
        self.set_current(int((event.position().x() - 3) // width))

    @override
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.set_current(self._current - 1)
        elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            self.set_current(self._current + 1)
        else:
            super().keyPressEvent(event)

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = outer.height() / 2
        p.setPen(QPen(QColor(theme.ACCENT), 2) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.SURFACE_HI))
        p.drawRoundedRect(outer, radius, radius)
        running = self._slide.state() == QVariantAnimation.State.Running
        chosen = self._segment(_value(self._slide, self._current) if running else self._current)
        p.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
        p.setBrush(QColor(theme.SURFACE))
        p.drawRoundedRect(chosen, chosen.height() / 2, chosen.height() / 2)
        p.setFont(self._font)
        for i, option in enumerate(self._options):
            p.setPen(QColor(theme.TEXT if i == self._current else theme.MUTED))
            p.drawText(self._segment(i), Qt.AlignmentFlag.AlignCenter, option)


class SettingRow(QWidget):
    """A setting's name on the left, its control on the right, an optional note below the name."""

    def __init__(self, name: str, control: QWidget, note: str = "", *, stretch_control: bool = False) -> None:
        super().__init__()
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 4, 0, 4)
        line.setSpacing(12)
        label = QLabel(name)
        label.setObjectName("settingName")
        label.setBuddy(control)
        if note:
            label.setToolTip(note)
            control.setToolTip(note)
        line.addWidget(label, 0 if stretch_control else 1)
        line.addWidget(control, 1 if stretch_control else 0, Qt.AlignmentFlag.AlignVCenter)
