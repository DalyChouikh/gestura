"""Mouse mode: turns tracked hands into cursor moves and clicks.

States
- DISABLED: switched off by the user (toggle or global hotkey). Nothing is sent to the system.
- SLEEPING: enabled but waiting. Holding an open palm for ``wake_hold_s`` arms it.
- ARMED: the hand drives the cursor. A thumb-index pinch holds the left button (click, or drag while held). A
  thumb-middle pinch holds the right button. Holding a fist for ``sleep_hold_s``, or the hand being gone for
  ``sleep_after_s``, puts it back to sleep.

A fist folds the thumb over the index, which also looks like a pinch, so while the hand is a fist nothing is clicked
and the cursor doesn't move; after it, a new click needs the fingers to open first.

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
import threading
from collections import deque
from dataclasses import dataclass
from enum import StrEnum

from gestura.core.settings import ControlSettings
from gestura.domain.filters import Hysteresis, OneEuroFilter
from gestura.domain.geometry import HandFeatures, hand_features
from gestura.domain.gestures import Pose
from gestura.domain.hand import Hand, Handedness, Landmark, TrackingResult
from gestura.domain.ports import MouseButton, PointerOutput, PoseClassifier

Point = tuple[float, float]
Region = tuple[float, float, float, float]  # left, top, right, bottom

#: After a click rollback, the cursor closes the gap to the hand at this fraction of the hand's own movement.
CATCH_UP_RATE = 0.5
_KNUCKLES = (Landmark.INDEX_MCP, Landmark.MIDDLE_MCP, Landmark.RING_MCP, Landmark.PINKY_MCP)
_HISTORY = 64  # frames kept for click rollback (~2 s at 30 fps, more than any sensible rollback window)


class ControlState(StrEnum):
    DISABLED = "disabled"
    SLEEPING = "sleeping"
    ARMED = "armed"


@dataclass(frozen=True, slots=True)
class ControlStatus:
    """Snapshot for the UI (read-only, safe to pass between threads)."""

    state: ControlState
    pose: Pose = Pose.NONE
    hold_progress: float = 0.0  # 0..1 while the wake (open palm) or sleep (fist) gesture is held
    features: HandFeatures | None = None
    anchor: Point | None = None  # in image coordinates (what the preview shows)
    cursor: Point | None = None  # normalised desktop coordinates
    button: MouseButton | None = None  # currently held button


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


class MouseController:
    """Not thread-safe except ``set_enabled``: call ``update``/``close`` from the tracking thread only."""

    def __init__(
        self, settings: ControlSettings, pointer: PointerOutput, classifier: PoseClassifier, *, mirrored: bool
    ) -> None:
        self._s = settings
        self._pointer = pointer
        self._classifier = classifier
        self._mirrored = mirrored
        self._region = view_region(settings)
        self._requested_enabled = threading.Event()
        if settings.enabled_on_start:
            self._requested_enabled.set()
        self._state = ControlState.DISABLED
        self._filters = tuple(OneEuroFilter(settings.smoothing_min_cutoff, settings.smoothing_beta) for _ in "xy")
        self._pinch = {
            MouseButton.LEFT: Hysteresis(settings.pinch_on, settings.pinch_off),
            MouseButton.RIGHT: Hysteresis(settings.pinch_on, settings.pinch_off),
        }
        self._button: MouseButton | None = None
        self._history: deque[_Sample] = deque(maxlen=_HISTORY)
        self._hand_point: Point | None = None  # last filtered hand position, in screen units
        self._offset: Point = (0.0, 0.0)  # cursor minus hand position, left by a click rollback
        self._hold_since: float | None = None  # when the current wake or sleep gesture started
        self._await_release = False  # after a fist: no click until both pinches have opened
        self._last_seen = 0.0

    # ------------------------------------------------------------------------------------------- public API
    def set_enabled(self, enabled: bool) -> None:
        """Thread-safe: takes effect on the next ``update``."""
        if enabled:
            self._requested_enabled.set()
        else:
            self._requested_enabled.clear()

    @property
    def enabled(self) -> bool:
        return self._requested_enabled.is_set()

    def update(self, tracking: TrackingResult) -> ControlStatus:
        now = tracking.timestamp_ms / 1000.0
        if not self._requested_enabled.is_set():
            self._enter(ControlState.DISABLED)
            return ControlStatus(ControlState.DISABLED)
        if self._state is ControlState.DISABLED:
            self._enter(ControlState.SLEEPING)

        hand = self._dominant(tracking.hands)
        if hand is None:
            self._hold_since = None
            if self._state is ControlState.ARMED and now - self._last_seen > self._s.sleep_after_s:
                self._enter(ControlState.SLEEPING)
            return ControlStatus(self._state, button=self._button)

        self._last_seen = now
        features = hand_features(hand)
        pose = self._classifier.classify(hand, features)
        anchor = knuckle_centre(hand)
        if self._state is ControlState.SLEEPING:
            return self._update_sleeping(now, pose, features, anchor)
        return self._update_armed(now, pose, features, anchor)

    def close(self) -> None:
        """Release any held button (called when tracking stops)."""
        self._release_button()

    # -------------------------------------------------------------------------------------------- internals
    def _held_for(self, now: float, holding: bool) -> float:
        """Seconds the current wake/sleep gesture has been held (0 when it isn't)."""
        if not holding:
            self._hold_since = None
            return 0.0
        if self._hold_since is None:
            self._hold_since = now
        return now - self._hold_since

    def _update_sleeping(self, now: float, pose: Pose, features: HandFeatures, anchor: Point) -> ControlStatus:
        held = self._held_for(now, pose is Pose.OPEN_PALM)
        if pose is not Pose.OPEN_PALM or held < self._s.wake_hold_s:
            progress = held / self._s.wake_hold_s if self._s.wake_hold_s else 0.0
            return ControlStatus(self._state, pose, progress, features, anchor)
        self._enter(ControlState.ARMED)
        return self._update_armed(now, pose, features, anchor)

    def _update_fist(self, now: float, pose: Pose, features: HandFeatures, anchor: Point) -> ControlStatus:
        """A fist ends any drag, freezes the cursor and, held long enough, puts control to sleep."""
        self._release_button()
        self._await_release = True
        held = self._held_for(now, holding=True)
        if held >= self._s.sleep_hold_s:
            self._enter(ControlState.SLEEPING)
            return ControlStatus(self._state, pose, 0.0, features, anchor)
        return ControlStatus(self._state, pose, held / self._s.sleep_hold_s, features, anchor)

    def _update_armed(self, now: float, pose: Pose, features: HandFeatures, anchor: Point) -> ControlStatus:
        if pose is Pose.FIST:
            return self._update_fist(now, pose, features, anchor)
        self._held_for(now, holding=False)
        cursor = self._follow(now, anchor)
        self._history.append(_Sample(now, cursor, features.pinch_index, features.pinch_middle))
        press, release = self._button_changes(features)
        if press is not None:
            cursor = self._rollback(now, press, cursor)
        self._pointer.move_to(*cursor)
        if release:
            self._release_button()
        if press is not None:
            self._press(press)
        return ControlStatus(self._state, pose, 0.0, features, anchor, cursor, self._button)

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

    def _enter(self, state: ControlState) -> None:
        if state is self._state:
            return
        self._release_button()
        self._hold_since = None
        self._await_release = False
        self._history.clear()
        self._hand_point = None
        self._offset = (0.0, 0.0)
        for f in self._filters:
            f.reset()
        for h in self._pinch.values():
            h.reset()
        self._state = state

    def _press(self, button: MouseButton) -> None:
        self._pointer.press(button)
        self._button = button

    def _release_button(self) -> None:
        if self._button is not None:
            self._pointer.release(self._button)
            self._button = None

    def _dominant(self, hands: tuple[Hand, ...]) -> Hand | None:
        return next((h for h in hands if h.handedness is self._s.dominant_hand), None)
