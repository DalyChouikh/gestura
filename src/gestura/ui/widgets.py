"""Small reusable widgets shared by the windows."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from gestura.application.gesture_control import ControlState
from gestura.domain.gestures import Pose
from gestura.ui import theme
from gestura.ui.gesture_guide import EMOJI_FONT, SYMBOL_FONT, Hint, mode_look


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
        self.body.setContentsMargins(2, 14, 2, 10)
        self.body.setSpacing(10)
        if title:
            label = QLabel(title.upper())
            label.setObjectName("cardTitle")
            self.body.addWidget(label)


class StatLine(QWidget):
    """A name and its value on one line, e.g. ``Frame rate    29.8 fps``."""

    EMPTY = "–"

    def __init__(self, name: str, unit: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._unit = unit
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(styled(QLabel(name), "detail"), 1)
        self._value = styled(QLabel(self.EMPTY), "statLine")
        line.addWidget(self._value)

    def set_value(self, text: str) -> None:
        shown = f"{text} {self._unit}" if self._unit and text != self.EMPTY else text
        if self._value.text() != shown:  # avoid needless relayouts
            self._value.setText(shown)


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


class GuideCard(Card):
    """The gestures of the current mode; the one the hand makes is highlighted. Rebuilt only when the mode changes."""

    def __init__(self, *, natural_scroll: bool, parent: QWidget | None = None) -> None:
        super().__init__("Gestures now", parent)
        self._natural_scroll = natural_scroll
        self._title = styled(QLabel(), "modeTitle")
        self._note = styled(QLabel(), "detail")
        self._note.setWordWrap(True)
        self.body.addWidget(self._title)
        self.body.addWidget(self._note)
        self._rows_box = QVBoxLayout()
        self._rows_box.setSpacing(2)
        self.body.addLayout(self._rows_box)
        self._rows: list[tuple[QFrame, Hint]] = []
        self._shown: tuple[ControlState | None, str] = (None, "")
        self._pose: Pose | None = None
        self.show_idle()

    def set_natural_scroll(self, natural: bool) -> None:
        self._natural_scroll = natural
        self._shown = (None, "")

    def show_idle(self) -> None:
        """Camera off: how to begin."""
        self._show(ControlState.SLEEPING, "Camera off", "Press Start, turn gestures on, then hold an open palm.")

    def show_status(self, state: ControlState, pose: Pose) -> None:
        if state is ControlState.DISABLED:
            self._show(state, "Gestures off", "Turn gestures on with the button above or the hotkey.")
        else:
            self._show(state, "", "")
        self._highlight(pose)

    def _show(self, state: ControlState, title: str, note: str) -> None:
        if self._shown == (state, title):
            return
        self._shown = (state, title)
        look = mode_look(state, natural_scroll=self._natural_scroll)
        self._title.setText(title or look.title)
        self._title.setProperty("mode", state.value)
        repolish(self._title)
        text = note or look.note
        self._note.setText(text)
        self._note.setVisible(bool(text))
        for row, _ in self._rows:
            self._rows_box.removeWidget(row)
            row.hide()  # deleteLater only acts on the next event loop turn
            row.deleteLater()
        self._rows = [(self._row(hint, state), hint) for hint in look.hints]
        for row, _ in self._rows:
            self._rows_box.addWidget(row)
        self._pose = None

    def _row(self, hint: Hint, state: ControlState) -> QFrame:
        row = styled(QFrame(), "guideRow")
        row.setProperty("mode", state.value)
        row.setMinimumHeight(30)
        line = QHBoxLayout(row)
        line.setContentsMargins(8, 5, 10, 5)
        line.setSpacing(10)
        icon = styled(QLabel(hint.icon), "guideIcon")
        icon_font = QFont()
        icon_font.setFamilies([f.strip() for f in (SYMBOL_FONT if hint.symbol else EMOJI_FONT).split(",")])
        icon_font.setPointSizeF(12)
        icon.setFont(icon_font)
        icon.setFixedWidth(24)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        line.addWidget(icon)
        line.addWidget(styled(QLabel(hint.gesture), "guideGesture"), 1)
        line.addWidget(styled(QLabel(hint.action), "guideAction"))
        return row

    def _highlight(self, pose: Pose) -> None:
        if pose is self._pose:
            return
        self._pose = pose
        for row, hint in self._rows:
            active = pose in hint.poses
            if row.property("active") != active:
                row.setProperty("active", active)
                repolish(row)
                for child in row.findChildren(QLabel):
                    repolish(child)


class Collapsible(QWidget):
    """A titled section that opens and closes; children go into ``body``."""

    def __init__(self, title: str, *, expanded: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        self._button = styled(QToolButton(), "disclosure")
        self._button.setText(title)
        self._button.setCheckable(True)
        self._button.setChecked(expanded)
        self._button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._content = QWidget()
        self.body = QVBoxLayout(self._content)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(10)
        column.addWidget(self._button)
        column.addWidget(self._content)
        self._button.toggled.connect(self._set_expanded)
        self._set_expanded(expanded)

    def _set_expanded(self, expanded: bool) -> None:
        self._button.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        self._content.setVisible(expanded)


def app_icon() -> QIcon:
    """Generated icon (no binary asset to ship): an ink rounded square with a paper-white serif 'G'."""
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.TEXT))
        painter.drawRoundedRect(0, 0, size, size, size * 0.24, size * 0.24)
        font = QFont(theme.DISPLAY_FAMILY.split(",")[0])
        font.setPixelSize(int(size * 0.66))
        painter.setFont(font)
        painter.setPen(QColor(theme.BG))
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "G")
        painter.end()
        icon.addPixmap(pixmap)
    return icon
