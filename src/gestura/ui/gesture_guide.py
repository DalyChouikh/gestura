"""What each mode offers, in words and icons, for the screen overlay, the preview and the main window.

Icons are text: Windows' colour emoji (Segoe UI Emoji) for hand signs and Segoe Fluent Icons for arrows, both part of
Windows 11, so nothing is downloaded or shipped.
"""

from __future__ import annotations

from dataclasses import dataclass

from gestura.application.gesture_control import ControlState
from gestura.domain.gestures import Pose
from gestura.ui import theme

EMOJI_FONT = "Segoe UI Emoji"
SYMBOL_FONT = "Segoe Fluent Icons, Segoe MDL2 Assets"

PALM, POINT, VICTORY, THUMBS_UP, FIST, OK = (
    "\u270b",
    "\u261d\ufe0f",
    "\u270c\ufe0f",
    "\U0001f44d",
    "\u270a",
    "\U0001f44c",
)
ARROW_UP, ARROW_DOWN, ARROW_LEFT_RIGHT = "\ue74a", "\ue74b", "\ue8ab"


@dataclass(frozen=True, slots=True)
class Hint:
    icon: str
    gesture: str
    action: str
    poses: frozenset[Pose] = frozenset()  # the poses that make this gesture, to highlight it while held
    symbol: bool = False  # icon from SYMBOL_FONT, otherwise an emoji


@dataclass(frozen=True, slots=True)
class ModeLook:
    title: str
    color: str  # theme colour
    hints: tuple[Hint, ...]
    note: str = ""  # one line before the hints


_VOLUME = Hint(THUMBS_UP, "Thumb up / down", "Volume", frozenset({Pose.THUMBS_UP, Pose.THUMBS_DOWN}))
_SLEEP = Hint(FIST, "Fist, held", "Sleep", frozenset({Pose.FIST}))


def mode_look(state: ControlState, *, natural_scroll: bool = True) -> ModeLook:
    if state is ControlState.MOUSE:
        return ModeLook(
            "Mouse mode",
            theme.SUCCESS,
            (
                Hint(POINT, "Point", "Move the cursor", frozenset({Pose.POINT})),
                Hint(OK, "Pinch index", "Click, hold to drag", frozenset({Pose.PINCH_INDEX})),
                Hint(OK, "Pinch middle", "Right click", frozenset({Pose.PINCH_MIDDLE})),
                Hint(VICTORY, "V sign, move", "Scroll", frozenset({Pose.TWO_FINGERS})),
                _VOLUME,
                Hint(PALM, "Palm, held still", "Swipe mode", frozenset({Pose.OPEN_PALM})),
                _SLEEP,
            ),
        )
    if state is ControlState.SWIPE:
        up, down = ("Next, scroll down", "Previous, scroll up") if natural_scroll else ("Scroll up", "Scroll down")
        return ModeLook(
            "Swipe mode",
            theme.ACCENT,
            (
                Hint(ARROW_UP, "Swipe up", up, symbol=True),
                Hint(ARROW_DOWN, "Swipe down", down, symbol=True),
                Hint(ARROW_LEFT_RIGHT, "Swipe left / right", "Track back / next", symbol=True),
                _VOLUME,
                Hint(PALM, "Palm, held still", "Mouse mode", frozenset({Pose.OPEN_PALM})),
                _SLEEP,
            ),
            note="Point, then swipe. The cursor stays still.",
        )
    if state is ControlState.SLEEPING:
        return ModeLook(
            "Sleeping", theme.MUTED, (Hint(PALM, "Open palm, held", "Wake up", frozenset({Pose.OPEN_PALM})),)
        )
    return ModeLook("Gestures off", theme.MUTED, ())


_HOLD_TITLES = {
    (ControlState.SLEEPING, ControlState.MOUSE): "Waking up",
    (ControlState.MOUSE, ControlState.SWIPE): "Switching to swipe mode",
    (ControlState.SWIPE, ControlState.MOUSE): "Switching to mouse mode",
    (ControlState.MOUSE, ControlState.SLEEPING): "Going to sleep",
    (ControlState.SWIPE, ControlState.SLEEPING): "Going to sleep",
}


def hold_title(state: ControlState, goal: ControlState) -> str:
    """What a pose held from ``state`` towards ``goal`` is doing, e.g. "Switching to swipe mode"."""
    return _HOLD_TITLES.get((state, goal), "Hold")
