"""Gestura's modes, and what each gesture does in them (team decision, 2026-12-09; docs/SPEC.md).

States
- DISABLED: switched off by the user (toggle or global hotkey). Nothing is sent to the system.
- SLEEPING: waiting. Holding an open palm for ``wake_hold_s`` goes to mouse mode.
- MOUSE: the hand moves the cursor, pinches click and drag (``CursorControl``). A V sign moved up or down scrolls.
  Holding an open palm still for ``switch_hold_s`` goes to swipe mode. The hand gone for ``sleep_after_s`` puts
  Gestura to sleep.
- SWIPE: the cursor stays where it is. A swipe made pointing scrolls (up/down, ``swipe_notches`` wheel notches) or
  changes track (left/right). Holding an open palm still goes back to mouse mode. The hand leaving the image doesn't
  put it to sleep: watching reels, the hand rests between swipes.
In both modes, thumbs up or down held changes the volume, and a fist held for ``sleep_hold_s`` puts Gestura to sleep.

Why two modes: moving the cursor quickly across the screen is the same movement as a swipe. During mouse use, the
swipe detector found 2 swipes nobody made in 2.8 minutes (docs/DIFFICULTIES.md), so swipes only act in swipe mode.

Holds: the pose model names the right pose in about 97% of the frames, so a strict 0.8 s hold (about 24 frames)
would often be broken by one wrong frame. A held pose survives other poses for up to ``hold_grace_s``, and a
single frame named a still pose (a fist, a V sign…) only pauses the cursor. After a hold changes the mode, the pose
must end before it counts again.

Switching between mouse and swipe mode: an open hand is the most natural resting and moving pose, and with a 0.8 s
hold the training recordings switched by accident 2 times a minute (5 a minute while people moved their hands
freely). The switch needs a longer hold (``switch_hold_s``) with the hand still (``switch_max_speed``): 0.25 a minute
on the training recordings, 0.93 on the test ones. Waking from sleep keeps the short hold.
"""

from __future__ import annotations

import math
import threading
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from gestura.application.gesture_recognition import Recognition
from gestura.application.mouse_control import CursorControl, Point, knuckle_centre
from gestura.core.settings import ControlSettings
from gestura.domain.filters import OneEuroFilter
from gestura.domain.geometry import HandFeatures, hand_features
from gestura.domain.gestures import Pose
from gestura.domain.hand import Hand, Landmark, TrackingResult
from gestura.domain.ports import KeyOutput, MouseButton, PointerOutput, PoseClassifier, SystemKey

#: How long the last action stays in the status (for the preview).
ACTION_SHOWN_S = 1.0
NOTCH = 120  # wheel units per notch (Windows)
_MIN_SCROLL = 10  # wheel units: smaller amounts wait, so a still hand doesn't send a trickle of tiny scrolls
_SPEED_WINDOW_S = 0.3
_SPEED_MIN_FRAMES = 4  # fewer frames in the window: speed unknown, so not still


class ControlState(StrEnum):
    DISABLED = "disabled"
    SLEEPING = "sleeping"
    MOUSE = "mouse"
    SWIPE = "swipe"


@dataclass(frozen=True, slots=True)
class ControlStatus:
    """Snapshot for the UI (read-only, safe to pass between threads)."""

    state: ControlState
    pose: Pose = Pose.NONE  # the held pose
    hold_progress: float = 0.0  # 0..1 while a pose that changes the mode is held
    hold_goal: ControlState | None = None  # what that hold leads to
    features: HandFeatures | None = None
    anchor: Point | None = None  # in image coordinates (what the preview shows)
    cursor: Point | None = None  # normalised desktop coordinates, in mouse mode
    button: MouseButton | None = None  # currently held button
    action: str = ""  # the last action, for ACTION_SHOWN_S


class SwipeSource(Protocol):
    """Swipes from the stream of frames (``SwipeDetector``)."""

    def update(self, t_ms: int, hand: Hand | None) -> Recognition | None: ...

    def reset(self) -> None: ...


#: Poses that don't drive the cursor.
_STILL = frozenset({Pose.FIST, Pose.OPEN_PALM, Pose.TWO_FINGERS, Pose.THUMBS_UP, Pose.THUMBS_DOWN})
_VOLUME = {Pose.THUMBS_UP: SystemKey.VOLUME_UP, Pose.THUMBS_DOWN: SystemKey.VOLUME_DOWN}
_PALM_GOAL = {
    ControlState.SLEEPING: ControlState.MOUSE,
    ControlState.MOUSE: ControlState.SWIPE,
    ControlState.SWIPE: ControlState.MOUSE,
}
_TRACKS = {"swipe_left": SystemKey.PREVIOUS_TRACK, "swipe_right": SystemKey.NEXT_TRACK}
_ACTION_NAMES = {
    SystemKey.VOLUME_UP: "Volume up",
    SystemKey.VOLUME_DOWN: "Volume down",
    SystemKey.NEXT_TRACK: "Next track",
    SystemKey.PREVIOUS_TRACK: "Previous track",
}


class _Hold:
    """The pose being held, since when, and whether its hold was already used. A new pose takes over once the held
    one hasn't been named for ``grace_s``; its time counts from its first frame."""

    def __init__(self, grace_s: float) -> None:
        self._grace_s = grace_s
        self.clear()

    def clear(self) -> None:
        self.pose = Pose.NONE
        self.since = 0.0
        self._seen = -math.inf
        self._next: tuple[Pose, float] | None = None  # another pose named since then, and since when
        self.used = False

    def update(self, now: float, pose: Pose) -> None:
        if pose is self.pose:
            self._seen, self._next = now, None
            return
        if self._next is None or self._next[0] is not pose:
            self._next = (pose, now)
        if now - self._seen > self._grace_s:
            (self.pose, self.since), self._seen, self._next, self.used = self._next, now, None, False

    def seconds(self, now: float) -> float:
        return now - self.since


class _Speed:
    """How fast the hand moves: knuckle centre over the last ``_SPEED_WINDOW_S``, in palm lengths per second
    (wrist to middle knuckle in the image), so it doesn't depend on the distance to the camera."""

    def __init__(self) -> None:
        self._points: deque[tuple[float, float, float]] = deque()

    def clear(self) -> None:
        self._points.clear()

    def update(self, now: float, hand: Hand, anchor: Point) -> float:
        self._points.append((now, anchor[0] * hand.aspect, anchor[1]))
        while now - self._points[0][0] > _SPEED_WINDOW_S:
            self._points.popleft()
        if len(self._points) < _SPEED_MIN_FRAMES:
            return math.inf
        wrist, knuckle = hand.landmarks[Landmark.WRIST], hand.landmarks[Landmark.MIDDLE_MCP]
        palm = max(math.hypot(float(knuckle[0] - wrist[0]) * hand.aspect, float(knuckle[1] - wrist[1])), 1e-3)
        (_, x0, y0), (_, x1, y1) = self._points[0], self._points[-1]
        return math.hypot(x1 - x0, y1 - y0) / palm / _SPEED_WINDOW_S


class GestureController:
    """Not thread-safe except ``set_enabled``: call ``update``/``close`` from the tracking thread only."""

    def __init__(
        self,
        settings: ControlSettings,
        pointer: PointerOutput,
        keys: KeyOutput,
        classifier: PoseClassifier,
        swipes: SwipeSource | None,
        *,
        mirrored: bool,
    ) -> None:
        self._s = settings
        self._pointer = pointer
        self._keys = keys
        self._classifier = classifier
        self._swipes = swipes
        self._cursor = CursorControl(settings, pointer, mirrored=mirrored)
        self._requested_enabled = threading.Event()
        if settings.enabled_on_start:
            self._requested_enabled.set()
        self._state = ControlState.DISABLED
        self._hold = _Hold(settings.hold_grace_s)
        self._speed = _Speed()
        self._last_seen = 0.0
        self._volume_at: tuple[SystemKey, float] | None = None  # the key the thumbs hold and when it next steps
        self._scroll_filter = OneEuroFilter(settings.smoothing_min_cutoff, settings.smoothing_beta)
        self._scroll_y: float | None = None
        self._scroll_left = 0.0  # wheel units not sent yet
        self._action = ""
        self._action_at = -math.inf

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
            self._hold.clear()
            return ControlStatus(ControlState.DISABLED)
        if self._state is ControlState.DISABLED:
            self._enter(ControlState.SLEEPING)

        hand = self._dominant(tracking.hands)
        if self._state is ControlState.SWIPE and self._swipes is not None:
            self._on_swipe(now, self._swipes.update(tracking.timestamp_ms, hand))
        if hand is None:
            self._hold.clear()
            self._speed.clear()
            self._end_scroll()
            self._volume_at = None
            if self._state is ControlState.MOUSE and now - self._last_seen > self._s.sleep_after_s:
                self._enter(ControlState.SLEEPING)
            return self._status(now)

        self._last_seen = now
        features = hand_features(hand)
        seen = self._classifier.classify(hand, features)
        anchor = knuckle_centre(hand)
        speed = self._speed.update(now, hand, anchor)
        awake = self._state in (ControlState.MOUSE, ControlState.SWIPE)
        moving_palm = awake and seen is Pose.OPEN_PALM and speed > self._s.switch_max_speed
        self._hold.update(now, Pose.NONE if moving_palm else seen)  # a moving palm doesn't count towards a switch
        pose, held = self._hold.pose, self._hold.seconds(now)

        goal, needed = self._goal(pose)
        if goal is not None and held >= needed:
            self._hold.used = True
            self._enter(goal)
            return self._status(now, pose=pose, features=features, anchor=anchor)
        if self._state is ControlState.MOUSE:
            self._mouse(now, pose, held, seen=seen, features=features, anchor=anchor)
        if awake:
            self._volume(now, pose)
        progress = min(held / needed, 1.0) if goal is not None and needed > 0 else 0.0
        return self._status(now, pose=pose, progress=progress, goal=goal, features=features, anchor=anchor)

    def close(self) -> None:
        """Release any held button (called when tracking stops)."""
        self._cursor.release_button()

    # -------------------------------------------------------------------------------------------- internals
    def _goal(self, pose: Pose) -> tuple[ControlState | None, float]:
        """The state the held pose leads to, if any, and how long it must be held."""
        if self._hold.used:
            return None, 0.0
        if pose is Pose.OPEN_PALM:
            needed = self._s.wake_hold_s if self._state is ControlState.SLEEPING else self._s.switch_hold_s
            return _PALM_GOAL.get(self._state), needed
        if pose is Pose.FIST and self._state in (ControlState.MOUSE, ControlState.SWIPE):
            return ControlState.SLEEPING, self._s.sleep_hold_s
        return None, 0.0

    def _mouse(self, now: float, pose: Pose, held: float, *, seen: Pose, features: HandFeatures, anchor: Point) -> None:
        if pose in _STILL and seen in _STILL:
            self._cursor.hold_still(features)  # a fist ends a drag; no click until the fingers open again
        if pose is Pose.TWO_FINGERS:
            self._scroll(now, held, anchor)
            return
        self._end_scroll()
        if seen in _STILL:
            return  # one frame named a still pose only pauses the cursor: no move, no click, the button stays
        self._cursor.update(now, features, anchor)

    def _scroll(self, now: float, held: float, anchor: Point) -> None:
        """V sign: the wheel follows the hand's height, after ``scroll_start_s`` (the hand settling into the pose)."""
        y = self._scroll_filter(anchor[1], now)
        if held >= self._s.scroll_start_s and self._scroll_y is not None:
            direction = 1.0 if self._s.natural_scroll else -1.0  # natural: hand up (y falls) = scroll down (< 0)
            self._scroll_left += (y - self._scroll_y) * self._s.scroll_gain * direction
            units = int(self._scroll_left)
            if abs(units) >= _MIN_SCROLL:
                self._pointer.scroll(units)
                self._scroll_left -= units
                self._show("Scrolling", now)
        self._scroll_y = y

    def _end_scroll(self) -> None:
        self._scroll_filter.reset()
        self._scroll_y = None
        self._scroll_left = 0.0

    def _volume(self, now: float, pose: Pose) -> None:
        """Thumbs up or down held: one volume step after ``volume_hold_s``, then one every ``volume_repeat_s``."""
        key = _VOLUME.get(pose)
        if key is None:
            self._volume_at = None
            return
        if self._volume_at is None or self._volume_at[0] is not key:
            self._volume_at = (key, self._hold.since + self._s.volume_hold_s)
        if now >= self._volume_at[1]:
            self._keys.tap(key)
            self._show(_ACTION_NAMES[key], now)
            self._volume_at = (key, max(self._volume_at[1] + self._s.volume_repeat_s, now))

    def _on_swipe(self, now: float, swipe: Recognition | None) -> None:
        if swipe is None:
            return
        if swipe.label in _TRACKS:
            key = _TRACKS[swipe.label]
            self._keys.tap(key)
            self._show(_ACTION_NAMES[key], now)
        elif swipe.label in ("swipe_up", "swipe_down"):
            down = (swipe.label == "swipe_up") == self._s.natural_scroll  # natural: swipe up = scroll down
            self._pointer.scroll((-1 if down else 1) * self._s.swipe_notches * NOTCH)
            self._show("Scroll down" if down else "Scroll up", now)

    def _show(self, action: str, now: float) -> None:
        self._action, self._action_at = action, now

    def _status(
        self,
        now: float,
        *,
        pose: Pose = Pose.NONE,
        progress: float = 0.0,
        goal: ControlState | None = None,
        features: HandFeatures | None = None,
        anchor: Point | None = None,
    ) -> ControlStatus:
        action = self._action if now - self._action_at <= ACTION_SHOWN_S else ""
        cursor = self._cursor.cursor if self._state is ControlState.MOUSE else None
        return ControlStatus(
            self._state, pose, progress, goal if progress > 0 else None, features, anchor, cursor,
            self._cursor.button, action,
        )  # fmt: skip

    def _enter(self, state: ControlState) -> None:
        if state is self._state:
            return
        self._cursor.reset()
        self._end_scroll()
        self._volume_at = None
        self._speed.clear()
        if state is ControlState.SWIPE and self._swipes is not None:
            self._swipes.reset()
        self._state = state

    def _dominant(self, hands: tuple[Hand, ...]) -> Hand | None:
        return next((h for h in hands if h.handedness is self._s.dominant_hand), None)
