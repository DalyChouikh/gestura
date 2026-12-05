"""Mouse mode: turns tracked hands into cursor moves and clicks.

States
- DISABLED: switched off by the user (toggle or global hotkey). Nothing is sent to the system.
- SLEEPING: enabled but waiting. Holding an open palm for ``wake_hold_s`` arms it.
- ARMED: the index fingertip drives the cursor. A thumb-index pinch holds the left button (click, or drag while
  held). A thumb-middle pinch holds the right button. If the hand is gone for ``sleep_after_s``, it sleeps again.

Steady clicks: a pinch pulls the index tip towards the thumb, which would move the cursor off its target right when
clicking. So the pointer is the knuckle (INDEX_MCP, which barely moves during a pinch) plus the knuckle-to-tip
offset, and that offset is frozen while the thumb is closer than ``pinch_guard`` to the index or middle tip. While
the hand is open this is exactly the fingertip; during a pinch or drag the whole hand still moves the cursor.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from enum import StrEnum

from gestura.core.settings import ControlSettings
from gestura.domain.filters import Hysteresis, OneEuroFilter
from gestura.domain.geometry import HandFeatures, hand_features
from gestura.domain.gestures import Pose
from gestura.domain.hand import Hand, Landmark, TrackingResult
from gestura.domain.ports import MouseButton, PointerOutput, PoseClassifier

Point = tuple[float, float]


class ControlState(StrEnum):
    DISABLED = "disabled"
    SLEEPING = "sleeping"
    ARMED = "armed"


@dataclass(frozen=True, slots=True)
class ControlStatus:
    """Snapshot for the UI (read-only, safe to pass between threads)."""

    state: ControlState
    pose: Pose = Pose.NONE
    wake_progress: float = 0.0  # 0..1 while an open palm is held during SLEEPING
    features: HandFeatures | None = None
    anchor: Point | None = None  # in image coordinates (what the preview shows)
    cursor: Point | None = None  # normalised desktop coordinates
    button: MouseButton | None = None  # currently held button


def map_to_region(x: float, y: float, s: ControlSettings) -> Point:
    """Stretch the active region of the image to [0, 1] on both axes, clamping outside it."""
    u = (x - s.region_left) / (s.region_right - s.region_left)
    v = (y - s.region_top) / (s.region_bottom - s.region_top)
    return min(max(u, 0.0), 1.0), min(max(v, 0.0), 1.0)


class MouseController:
    """Not thread-safe except ``set_enabled``: call ``update``/``close`` from the tracking thread only."""

    def __init__(
        self, settings: ControlSettings, pointer: PointerOutput, classifier: PoseClassifier, *, mirrored: bool
    ) -> None:
        self._s = settings
        self._pointer = pointer
        self._classifier = classifier
        self._mirrored = mirrored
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
        self._tip_offset: Point | None = None
        self._palm_since: float | None = None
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
            self._palm_since = None
            if self._state is ControlState.ARMED and now - self._last_seen > self._s.sleep_after_s:
                self._enter(ControlState.SLEEPING)
            return ControlStatus(self._state, button=self._button)

        self._last_seen = now
        features = hand_features(hand)
        pose = self._classifier.classify(hand, features)
        anchor = self._pointer_point(hand, features)
        if self._state is ControlState.SLEEPING:
            return self._update_sleeping(now, pose, features, anchor)
        return self._update_armed(now, pose, features, anchor)

    def close(self) -> None:
        """Release any held button (called when tracking stops)."""
        self._release_button()

    # -------------------------------------------------------------------------------------------- internals
    def _update_sleeping(self, now: float, pose: Pose, features: HandFeatures, anchor: Point) -> ControlStatus:
        if pose is not Pose.OPEN_PALM:
            self._palm_since = None
            return ControlStatus(self._state, pose, 0.0, features, anchor)
        if self._palm_since is None:
            self._palm_since = now
        held = now - self._palm_since
        if held < self._s.wake_hold_s:
            return ControlStatus(self._state, pose, held / self._s.wake_hold_s, features, anchor)
        self._enter(ControlState.ARMED)
        return self._update_armed(now, pose, features, anchor)

    def _update_armed(self, now: float, pose: Pose, features: HandFeatures, anchor: Point) -> ControlStatus:
        x = anchor[0] if self._mirrored else 1.0 - anchor[0]  # moving the hand right always moves the cursor right
        target = map_to_region(x, anchor[1], self._s)
        cursor = (self._filters[0](target[0], now), self._filters[1](target[1], now))
        self._pointer.move_to(*cursor)
        self._update_buttons(features)
        return ControlStatus(self._state, pose, 1.0, features, anchor, cursor, self._button)

    def _update_buttons(self, f: HandFeatures) -> None:
        left = self._pinch[MouseButton.LEFT].update(f.pinch_index)
        right = self._pinch[MouseButton.RIGHT].update(f.pinch_middle)
        if self._button is None:
            # Both may be "on" when the fingers bunch together; the tighter pinch wins.
            if left and (not right or f.pinch_index <= f.pinch_middle):
                self._press(MouseButton.LEFT)
            elif right:
                self._press(MouseButton.RIGHT)
        elif not (left if self._button is MouseButton.LEFT else right):
            self._release_button()

    def _enter(self, state: ControlState) -> None:
        if state is self._state:
            return
        self._release_button()
        self._palm_since = None
        self._tip_offset = None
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

    def _pointer_point(self, hand: Hand, f: HandFeatures) -> Point:
        """The index fingertip, held steady during pinches (see the module docstring)."""
        knuckle = hand.landmarks[Landmark.INDEX_MCP, :2]
        tip = hand.landmarks[Landmark.INDEX_TIP, :2]
        if self._tip_offset is None or min(f.pinch_index, f.pinch_middle) >= self._s.pinch_guard:
            self._tip_offset = (float(tip[0] - knuckle[0]), float(tip[1] - knuckle[1]))
        return float(knuckle[0]) + self._tip_offset[0], float(knuckle[1]) + self._tip_offset[1]


def region_in_image(s: ControlSettings, *, mirrored: bool) -> tuple[float, float, float, float]:
    """The active region as (left, top, right, bottom) fractions of the displayed image."""
    if mirrored:
        return s.region_left, s.region_top, s.region_right, s.region_bottom
    return 1.0 - s.region_right, s.region_top, 1.0 - s.region_left, s.region_bottom
