"""On-screen overlay while the camera runs: a thin coloured edge around every screen and a status card at the bottom
right of the main screen (team decision, 2026-12-09).

- The edge shows the mode at a glance: green in mouse mode, blue in swipe mode, amber while a pose that changes the
  mode is held, dimmed grey while sleeping. Hidden while gestures are off.
- The card shows Live, the mode and the last action. After a mode change, and while a mode-changing pose is held, it
  lists the gestures of the mode (``InterfaceSettings.hint_seconds``), then shrinks to a pill.

Every window is click-through (``WindowTransparentForInput``), never takes the focus and has no taskbar entry, so the
overlay never gets in the way of the mouse or the keyboard. The edges are four thin opaque windows per screen rather
than one transparent full-screen window, which Windows would have to blend over the whole desktop at every repaint;
the card repaints only when what it shows changes, not at the camera's frame rate.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import override

from PySide6.QtCore import QObject, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPaintEvent, QPen, QScreen
from PySide6.QtWidgets import QWidget

from gestura.application.gesture_control import ControlState, ControlStatus
from gestura.core.settings import InterfaceSettings
from gestura.ui import theme
from gestura.ui.gesture_guide import EMOJI_FONT, SYMBOL_FONT, Hint, hold_title, mode_look

_FLAGS = (
    Qt.WindowType.Tool
    | Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint
    | Qt.WindowType.WindowTransparentForInput
    | Qt.WindowType.WindowDoesNotAcceptFocus
    | Qt.WindowType.NoDropShadowWindowHint
)
_MARGIN = 16  # card distance from the screen's work area edges
_WIDTH = 320
_GESTURE_WIDTH = 140  # gesture names are clipped to this, so they never run into the action
_PAD = 14
_ROW = 26
_HEADER = 22
_CHECK_MS = 250  # how often the card checks whether its hint time is over
_SLEEP_OPACITY = 0.45


def _overlay_window(widget: QWidget) -> None:
    widget.setWindowFlags(_FLAGS)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)


def _font(size: float, *, family: str = "", bold: bool = False) -> QFont:
    font = QFont(family or theme.FONT_FAMILY.split(",")[0])
    font.setFamilies([f.strip() for f in (family or theme.FONT_FAMILY).split(",")])
    font.setPointSizeF(size)
    font.setBold(bold)
    return font


# ------------------------------------------------------------------------------------------------- the edge
class _Strip(QWidget):
    def __init__(self) -> None:
        super().__init__(None)
        _overlay_window(self)
        self._color = QColor(theme.MUTED)

    def set_color(self, color: QColor) -> None:
        if color != self._color:
            self._color = color
            self.update()

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        QPainter(self).fillRect(self.rect(), self._color)


class ScreenEdges:
    """Four strips around each screen; follows screens being added, removed or resized."""

    def __init__(self, width: int) -> None:
        self._width = width
        self._strips: dict[QScreen, tuple[_Strip, ...]] = {}
        self._color: QColor | None = None
        self._opacity = 1.0
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.screenAdded.connect(self._layout)
            app.screenRemoved.connect(self._forget)

    def show(self, color: QColor, opacity: float = 1.0) -> None:
        if (color, opacity) == (self._color, self._opacity):
            return  # called on every frame: only a change moves windows
        self._color, self._opacity = color, opacity
        self._layout()

    def hide(self) -> None:
        self._color = None
        for strips in self._strips.values():
            for strip in strips:
                strip.hide()

    def close(self) -> None:
        for strips in self._strips.values():
            for strip in strips:
                strip.close()
                strip.deleteLater()
        self._strips.clear()

    def _layout(self, *_: object) -> None:
        if self._color is None:
            return
        for screen in QGuiApplication.screens():
            if screen not in self._strips:
                self._strips[screen] = (_Strip(), _Strip(), _Strip(), _Strip())
                screen.geometryChanged.connect(self._layout)
            g, w = screen.geometry(), self._width
            rects = (
                QRect(g.left(), g.top(), g.width(), w),
                QRect(g.left(), g.bottom() - w + 1, g.width(), w),
                QRect(g.left(), g.top() + w, w, g.height() - 2 * w),
                QRect(g.right() - w + 1, g.top() + w, w, g.height() - 2 * w),
            )
            for strip, rect in zip(self._strips[screen], rects, strict=True):
                strip.setGeometry(rect)
                strip.set_color(self._color)
                strip.setWindowOpacity(self._opacity)
                strip.show()

    def _forget(self, screen: QScreen) -> None:
        for strip in self._strips.pop(screen, ()):
            strip.close()
            strip.deleteLater()


# ------------------------------------------------------------------------------------------------- the card
@dataclass(frozen=True, slots=True)
class CardView:
    """Everything the card draws; the card repaints only when this changes."""

    title: str
    color: str
    action: str = ""
    hints: tuple[Hint, ...] = ()
    note: str = ""
    progress: float = 0.0  # 0..1, a mode-changing pose being held
    progress_text: str = ""


class StatusCard(QWidget):
    def __init__(self) -> None:
        super().__init__(None)
        _overlay_window(self)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._view: CardView | None = None

    def show_view(self, view: CardView) -> None:
        if view == self._view and self.isVisible():
            return
        resize = self._view is None or (view.hints, bool(view.progress)) != (
            self._view.hints,
            bool(self._view.progress),
        )
        self._view = view
        if resize:
            self._place()
        self.show()
        self.update()

    def _height(self) -> int:
        view = self._view
        if view is None:
            return 0
        height = 2 * _PAD + _HEADER
        if view.hints:
            height += 8 + _ROW * len(view.hints) + (_ROW if view.note else 0)
        if view.progress > 0:
            height += 30
        return height

    def _place(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()  # above the taskbar
        h = self._height()
        self.setGeometry(area.right() - _WIDTH - _MARGIN + 1, area.bottom() - h - _MARGIN + 1, _WIDTH, h)

    @override
    def paintEvent(self, event: QPaintEvent) -> None:
        view = self._view
        if view is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        background = QColor(theme.SURFACE)
        background.setAlpha(250)
        p.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
        p.setBrush(background)
        p.drawRoundedRect(box, 12, 12)

        y = float(_PAD)
        self._draw_header(p, view, y)
        y += _HEADER
        if view.hints:
            y += 8
            if view.note:
                p.setFont(_font(9.5))
                p.setPen(QColor(theme.MUTED))
                p.drawText(QRectF(_PAD, y, _WIDTH - 2 * _PAD, _ROW), Qt.AlignmentFlag.AlignVCenter, view.note)
                y += _ROW
            for hint in view.hints:
                self._draw_hint(p, hint, y)
                y += _ROW
        if view.progress > 0:
            self._draw_progress(p, view, y + 8)

    def _draw_header(self, p: QPainter, view: CardView, y: float) -> None:
        mid = y + _HEADER / 2
        live = QColor(theme.DANGER)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(live)
        p.drawEllipse(QPointF(_PAD + 4, mid), 4, 4)
        p.setFont(_font(9, bold=True))
        p.setPen(live)
        p.drawText(QRectF(_PAD + 13, y, 40, _HEADER), Qt.AlignmentFlag.AlignVCenter, "LIVE")
        p.setPen(QColor(theme.BORDER))
        p.drawLine(QPointF(_PAD + 50, y + 4), QPointF(_PAD + 50, y + _HEADER - 4))
        p.setFont(_font(12, family=theme.DISPLAY_FAMILY))
        p.setPen(QColor(view.color))
        p.drawText(QRectF(_PAD + 60, y, 130, _HEADER), Qt.AlignmentFlag.AlignVCenter, view.title)
        if view.action:
            p.setFont(_font(9.5))
            p.setPen(QColor(theme.TEXT))
            area = QRectF(_PAD + 150, y, _WIDTH - 2 * _PAD - 150, _HEADER)
            text = QFontMetricsF(p.font()).elidedText(view.action, Qt.TextElideMode.ElideRight, area.width())
            p.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, text)

    def _draw_hint(self, p: QPainter, hint: Hint, y: float) -> None:
        p.setFont(_font(11, family=SYMBOL_FONT) if hint.symbol else _font(11, family=EMOJI_FONT))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(_PAD, y, 26, _ROW), Qt.AlignmentFlag.AlignCenter, hint.icon)
        p.setFont(_font(9.5))
        p.setPen(QColor(theme.MUTED))
        gesture = QFontMetricsF(p.font()).elidedText(hint.gesture, Qt.TextElideMode.ElideRight, _GESTURE_WIDTH)
        p.drawText(QRectF(_PAD + 34, y, _GESTURE_WIDTH, _ROW), Qt.AlignmentFlag.AlignVCenter, gesture)
        p.setPen(QColor(theme.TEXT))
        p.drawText(
            QRectF(_PAD + 40 + _GESTURE_WIDTH, y, _WIDTH - 2 * _PAD - 40 - _GESTURE_WIDTH, _ROW),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            hint.action,
        )

    def _draw_progress(self, p: QPainter, view: CardView, y: float) -> None:
        warning = QColor(theme.WARNING)
        p.setFont(_font(9.5, bold=True))
        p.setPen(warning)
        p.drawText(QRectF(_PAD, y, _WIDTH - 2 * _PAD, 14), Qt.AlignmentFlag.AlignVCenter, view.progress_text)
        track = QRectF(_PAD, y + 18, _WIDTH - 2 * _PAD, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BORDER))
        p.drawRoundedRect(track, 2, 2)
        p.setBrush(warning)
        p.drawRoundedRect(QRectF(track.x(), track.y(), track.width() * view.progress, track.height()), 2, 2)


# --------------------------------------------------------------------------------------------- the controller
class ScreenOverlay(QObject):
    """Turns the controller's status into what the edge and the card show. Lives on the GUI thread."""

    def __init__(self, settings: InterfaceSettings, *, natural_scroll: bool, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._natural_scroll = natural_scroll
        self._edges = ScreenEdges(settings.edge_width)
        self._card = StatusCard()
        self._state: ControlState | None = None
        self._hints_until = 0.0
        self._last: ControlStatus | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(_CHECK_MS)
        self._timer.timeout.connect(self._refresh)

    @property
    def enabled(self) -> bool:
        return self._settings.screen_overlay

    def configure(self, settings: InterfaceSettings, *, natural_scroll: bool) -> None:
        if settings.edge_width != self._settings.edge_width:
            self._edges.close()
            self._edges = ScreenEdges(settings.edge_width)
        self._settings, self._natural_scroll = settings, natural_scroll
        if not settings.screen_overlay:
            self.hide()

    def show_status(self, status: ControlStatus) -> None:
        """Called for every frame while the camera runs."""
        if not self._settings.screen_overlay:
            return
        if status.state is not self._state:
            self._state = status.state
            self._hints_until = time.monotonic() + self._settings.hint_seconds
        self._last = status
        if not self._timer.isActive():
            self._timer.start()
        self._refresh()

    def hide(self) -> None:
        self._timer.stop()
        self._state = self._last = None
        self._edges.hide()
        self._card.hide()

    def close(self) -> None:
        self.hide()
        self._edges.close()
        self._card.close()
        self._card.deleteLater()

    def _refresh(self) -> None:
        status = self._last
        if status is None:
            return
        look = mode_look(status.state, natural_scroll=self._natural_scroll)
        holding = status.hold_progress > 0 and status.hold_goal is not None
        if status.state is ControlState.DISABLED:
            self._edges.hide()
        elif holding:
            self._edges.show(QColor(theme.WARNING))
        elif status.state is ControlState.SLEEPING:
            self._edges.show(QColor(theme.MUTED), _SLEEP_OPACITY)
        else:
            self._edges.show(QColor(look.color))
        show_hints = holding or time.monotonic() < self._hints_until
        self._card.show_view(
            CardView(
                look.title,
                look.color,
                status.action,
                look.hints if show_hints else (),
                look.note if show_hints else "",
                round(status.hold_progress, 2) if holding else 0.0,
                hold_title(status.state, status.hold_goal) if holding and status.hold_goal is not None else "",
            )
        )
