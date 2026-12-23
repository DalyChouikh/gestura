"""What each mode offers, in the words and hands the interface shows."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from gestura.application.gesture_control import ControlState
from gestura.domain.gestures import Pose


@dataclass(frozen=True, slots=True)
class Hint:
    pose: str  # the hand to draw, and the pose that lights this row up
    gesture: str
    action: str
    motion: str = ""  # how the drawn hand moves: "pinch", "vertical", "horizontal", "hold", "tilt"


_ALWAYS = (
    Hint(Pose.THUMBS_UP, "Thumb up or down", "Volume", "tilt"),
    Hint(Pose.OPEN_PALM, "Hold an open hand", "Switch mode", "hold"),
    Hint(Pose.FIST, "Hold a fist", "Sleep", "hold"),
)
HINTS: dict[ControlState, tuple[Hint, ...]] = {
    ControlState.MOUSE: (
        Hint(Pose.POINT, "Point", "Move", "horizontal"),
        Hint(Pose.PINCH_INDEX, "Pinch", "Click, drag", "pinch"),
        Hint(Pose.PINCH_MIDDLE, "Pinch the middle finger", "Right click", "pinch"),
        Hint(Pose.TWO_FINGERS, "V, up or down", "Scroll", "vertical"),
        *_ALWAYS,
    ),
    ControlState.SWIPE: (
        Hint(Pose.PINCH_INDEX, "Pinch and pull", "Scroll", "vertical"),
        Hint(Pose.POINT, "Flick up or down", "Next, previous", "vertical"),
        Hint(Pose.POINT, "Flick left or right", "Change track", "horizontal"),
        *_ALWAYS,
    ),
    ControlState.SLEEPING: (Hint(Pose.OPEN_PALM, "Hold an open hand", "Wake", "hold"),),
    ControlState.DISABLED: (),
}
TITLES = {
    ControlState.MOUSE: "Mouse",
    ControlState.SWIPE: "Swipe",
    ControlState.SLEEPING: "Asleep",
    ControlState.DISABLED: "Paused",
}
_HOLD_TITLES = {
    ControlState.MOUSE: "Mouse",
    ControlState.SWIPE: "Swipe",
    ControlState.SLEEPING: "Going to sleep",
}


def hints(state: ControlState, *, natural: bool = True) -> list[dict[str, str]]:
    """The gestures of a mode, as QML reads them. ``natural``: content follows the hand, so up is next."""
    rows = [{k: str(v) for k, v in asdict(h).items()} for h in HINTS[state]]
    if not natural:
        for row in rows:
            row["action"] = {"Next, previous": "Previous, next"}.get(row["action"], row["action"])
    return rows


def hold_title(state: ControlState, goal: ControlState) -> str:
    """What a pose held from ``state`` towards ``goal`` is doing."""
    return "Waking up" if state is ControlState.SLEEPING else _HOLD_TITLES[goal]
