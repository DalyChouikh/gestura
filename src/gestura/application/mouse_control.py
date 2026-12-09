"""Mouse mode's cursor and buttons: the hand moves the cursor, a thumb-index pinch holds the left button (click, or
drag while held), a thumb-middle pinch holds the right button. The modes, and when the cursor is driven at all, are
decided by ``gestura.application.gesture_control``.

When the hand makes a pose that doesn't drive the cursor (a fist, a V sign…), ``hold_still`` releases any button and
a new click needs the fingers to open first: a fist folds the thumb over the index, which also looks like a pinch.

Design choices, each measured on a real recording (``tools/analyze_capture.py``, see docs/DIFFICULTIES.md):
- The cursor follows the centre of the four knuckles. During a pinch it moved ~14 screen px, against ~29 px for
  the index knuckle alone and ~155 px for the index fingertip, which is the finger doing the pinch.
- Click rollback: the hand still moves a little while the fingers close. When a button is pressed, the cursor goes
  back to where it was just before the fingers started closing (the highest pinch distance within
  ``click_rollback_s``), so the click lands on what the user was pointing at.
- Catch-up: after a rollback the cursor is offset from the hand. The offset shrinks only while the hand moves
  (``CATCH_UP_RATE`` of the hand's movement), so a still hand never sees the cursor drift on its own, and a
  double click stays in place.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

from gestura.core.settings import ControlSettings
from gestura.domain.filters import Hysteresis, OneEuroFilter
from gestura.domain.geometry import HandFeatures
from gestura.domain.hand import Hand, Handedness, Landmark
from gestura.domain.ports import MouseButton, PointerOutput

Point = tuple[float, float]
Region = tuple[float, float, float, float]  # left, top, right, bottom

#: After a click rollback, the cursor closes the gap to the hand at this fraction of the hand's own movement.
CATCH_UP_RATE = 0.5
_KNUCKLES = (Landmark.INDEX_MCP, Landmark.MIDDLE_MCP, Landmark.RING_MCP, Landmark.PINKY_MCP)
_HISTORY = 64  # frames kept for click rollback (~2 s at 30 fps, more than any sensible rollback window)


@dataclass(frozen=True, slots=True)
class _Sample:
    t: float
    cursor: Point
    pinch_index: float
    pinch_middle: float

    def pinch(self, button: MouseButton) -> float:
        return self.pinch_index if button is MouseButton.LEFT else self.pinch_middle


def knuckle_centre(hand: Hand) -> Point:
    """The steadiest point of the hand during pinches (image coordinates)."""
    x, y = hand.landmarks[list(_KNUCKLES), :2].mean(axis=0)
    return float(x), float(y)


def view_region(s: ControlSettings) -> Region:
    """The active region in the user's view (as in a mirror). Settings describe it for the right hand."""
    if s.dominant_hand is Handedness.RIGHT:
        return s.region_left, s.region_top, s.region_right, s.region_bottom
    return 1.0 - s.region_right, s.region_top, 1.0 - s.region_left, s.region_bottom


def region_in_image(s: ControlSettings, *, mirrored: bool) -> Region:
    """The active region as (left, top, right, bottom) fractions of the displayed image."""
    left, top, right, bottom = view_region(s)
    return (left, top, right, bottom) if mirrored else (1.0 - right, top, 1.0 - left, bottom)


def map_to_region(x: float, y: float, region: Region) -> Point:
    """Stretch ``region`` (view coordinates) to [0, 1] on both axes, clamping outside it."""
    left, top, right, bottom = region
    return _clamp((x - left) / (right - left)), _clamp((y - top) / (bottom - top))


def _clamp(v: float) -> float:
    return min(max(v, 0.0), 1.0)


class CursorControl:
    """Not thread-safe: call it from the tracking thread only."""

    def __init__(self, settings: ControlSettings, pointer: PointerOutput, *, mirrored: bool) -> None:
        self._s = settings
        self._pointer = pointer
        self._mirrored = mirrored
        self._region = view_region(settings)
        self._filters = tuple(OneEuroFilter(settings.smoothing_min_cutoff, settings.smoothing_beta) for _ in "xy")
        self._pinch = {
            MouseButton.LEFT: Hysteresis(settings.pinch_on, settings.pinch_off),
            MouseButton.RIGHT: Hysteresis(settings.pinch_on, settings.pinch_off),
        }
        self._button: MouseButton | None = None
        self._history: deque[_Sample] = deque(maxlen=_HISTORY)
        self._hand_point: Point | None = None  # last filtered hand position, in screen units
        self._offset: Point = (0.0, 0.0)  # cursor minus hand position, left by a click rollback
        self._await_release = False  # after hold_still: no click until both pinches have opened
        self._cursor: Point | None = None

    @property
    def button(self) -> MouseButton | None:
        return self._button

    @property
    def cursor(self) -> Point | None:
        return self._cursor

    def update(self, now: float, features: HandFeatures, anchor: Point) -> Point:
        """Move the cursor with the hand and press or release buttons; returns the cursor position."""
        cursor = self._follow(now, anchor)
        self._history.append(_Sample(now, cursor, features.pinch_index, features.pinch_middle))
        press, release = self._button_changes(features)
        if press is not None:
            cursor = self._rollback(now, press, cursor)
        self._pointer.move_to(*cursor)
        self._cursor = cursor
        if release:
            self.release_button()
        if press is not None:
            self._press(press)
        return cursor

    def hold_still(self, features: HandFeatures) -> None:
        """The hand makes a pose that doesn't drive the cursor: release any button, and if the thumb touches a
        fingertip (a fist folds it over the index), no click until it has left it."""
        self.release_button()
        left = self._pinch[MouseButton.LEFT].update(features.pinch_index)
        right = self._pinch[MouseButton.RIGHT].update(features.pinch_middle)
        self._await_release = left or right

    def reset(self) -> None:
        """Forget the hand (a change of mode): release any button and start over."""
        self.release_button()
        self._await_release = False
        self._history.clear()
        self._hand_point = None
        self._offset = (0.0, 0.0)
        self._cursor = None
        for f in self._filters:
            f.reset()
        for h in self._pinch.values():
            h.reset()

    def release_button(self) -> None:
        if self._button is not None:
            self._pointer.release(self._button)
            self._button = None

    def _follow(self, now: float, anchor: Point) -> Point:
        """Smoothed hand position on screen, plus what is left of a click rollback offset."""
        x = anchor[0] if self._mirrored else 1.0 - anchor[0]  # moving the hand right always moves the cursor right
        tx, ty = map_to_region(x, anchor[1], self._region)
        hand = (self._filters[0](tx, now), self._filters[1](ty, now))
        if self._button is None and self._hand_point is not None and self._offset != (0.0, 0.0):
            moved = math.dist(hand, self._hand_point)
            size = math.hypot(*self._offset)
            scale = max(size - CATCH_UP_RATE * moved, 0.0) / size
            self._offset = (self._offset[0] * scale, self._offset[1] * scale)
        self._hand_point = hand
        return _clamp(hand[0] + self._offset[0]), _clamp(hand[1] + self._offset[1])

    def _rollback(self, now: float, button: MouseButton, cursor: Point) -> Point:
        """Where the user pointed just before the fingers started closing."""
        recent = [s for s in self._history if now - s.t <= self._s.click_rollback_s]
        if not recent:
            return cursor
        target = max(recent, key=lambda s: s.pinch(button)).cursor
        self._offset = (self._offset[0] + target[0] - cursor[0], self._offset[1] + target[1] - cursor[1])
        return target

    def _button_changes(self, f: HandFeatures) -> tuple[MouseButton | None, bool]:
        """(button to press, whether to release the held one) for this frame."""
        left = self._pinch[MouseButton.LEFT].update(f.pinch_index)
        right = self._pinch[MouseButton.RIGHT].update(f.pinch_middle)
        if self._await_release:
            self._await_release = left or right
            return None, False
        if self._button is None:
            # Both may be "on" when the fingers bunch together; the tighter pinch wins.
            if left and (not right or f.pinch_index <= f.pinch_middle):
                return MouseButton.LEFT, False
            return (MouseButton.RIGHT if right else None), False
        return None, not (left if self._button is MouseButton.LEFT else right)

    def _press(self, button: MouseButton) -> None:
        self._pointer.press(button)
        self._button = button
