"""Gestura's modes, and what each gesture does in them (team decision, 2026-12-09; docs/SPEC.md).

States
- DISABLED: switched off by the user (toggle or global hotkey). Nothing is sent to the system.
- SLEEPING: waiting. Holding an open palm for ``wake_hold_s`` goes to mouse mode.
- MOUSE: the hand moves the cursor, pinches click and drag (``CursorControl``). A V sign moved up or down scrolls.
  Holding an open palm still for ``switch_hold_s`` goes to swipe mode. The hand gone for ``sleep_after_s`` puts
  Gestura to sleep.
- SWIPE: the cursor stays where it is. Pinching takes hold of the page, as a finger on a phone: it follows the hand,
  a flick keeps it going, and a pinch flicked sideways changes track. A swipe made pointing turns the page (up/down:
  Page Down and Page Up, what a presenter's clicker sends; or ``swipe_notches`` wheel notches) or changes track
  (left/right). Holding an open palm still goes back to mouse mode.
  The hand leaving the image doesn't put it to sleep: watching reels, the hand rests between swipes.
In both modes, thumbs up or down held changes the volume, and a fist held for ``sleep_hold_s`` puts Gestura to sleep.

Why two modes: moving the cursor quickly across the screen is the same movement as a swipe. During mouse use, the
swipe detector found 2 swipes nobody made in 2.8 minutes (docs/DIFFICULTIES.md), so swipes only act in swipe mode.

Why a pinch as well as swipes: a swipe has to be told apart from the hand coming back and from moving about, by its
shape alone. With a pinch, the user says when the movement starts and ends, and brings the hand back with the fingers
open. It is how headsets scroll, and it needs no swipe model.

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
from gestura.application.pinch import PinchDetector
from gestura.application.scrolling import NOTCH, DragScroll
from gestura.core.settings import ControlSettings
from gestura.domain.geometry import HandFeatures, hand_features
from gestura.domain.gestures import Pose, PoseReading
from gestura.domain.hand import Hand, Landmark, TrackingResult
from gestura.domain.ports import KeyOutput, MouseButton, PointerOutput, PoseClassifier, SystemKey

#: How long the last action stays in the status (for the preview).
ACTION_SHOWN_S = 1.0
#: The hand gone this long lets go of a held button, and the cursor picks the hand up again where it comes back.
_LOST_S = 0.5
_LOST_CURSOR_S = 0.15
#: After a pinch in swipe mode, swipes don't count for this long: the same movement is still in the swipe model's view.
_AFTER_TOUCH_S = 0.8
#: A pinch flicked sideways: at least this far (palm lengths), and this much more sideways than up or down.
_FLICK_TRAVEL, _FLICK_SIDEWAYS = 0.6, 1.5
_TOUCH_SLOP = 0.12  # palm lengths a pinch moves before the page follows, so a sideways flick doesn't scroll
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
    SystemKey.NEXT_PAGE: "Next",
    SystemKey.PREVIOUS_PAGE: "Previous",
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


@dataclass(slots=True)
class _Touch:
    """A pinch holding the page in swipe mode: where it began and is now, in the user's view (image heights)."""

    start: Point
    palm: float
    now: Point
    scrolling: bool = False

    def travel(self) -> tuple[float, float]:
        return (self.now[0] - self.start[0]) / self.palm, (self.now[1] - self.start[1]) / self.palm


def _palm(hand: Hand) -> float:
    """The palm's length in the image (image heights): wrist to middle knuckle."""
    wrist, knuckle = hand.landmarks[Landmark.WRIST], hand.landmarks[Landmark.MIDDLE_MCP]
    return max(math.hypot(float(knuckle[0] - wrist[0]) * hand.aspect, float(knuckle[1] - wrist[1])), 1e-3)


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
        (_, x0, y0), (_, x1, y1) = self._points[0], self._points[-1]
        return math.hypot(x1 - x0, y1 - y0) / _palm(hand) / _SPEED_WINDOW_S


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
        self._mirrored = mirrored
        self._cursor = CursorControl(settings, pointer, mirrored=mirrored)
        self._pinch = PinchDetector(settings)  # swipe mode's; mouse mode has its own
        self._touch: _Touch | None = None
        self._touched_at = -math.inf
        self._requested_enabled = threading.Event()
        if settings.enabled_on_start:
            self._requested_enabled.set()
        self._state = ControlState.DISABLED
        self._hold = _Hold(settings.hold_grace_s)
        self._speed = _Speed()
        self._last_seen = 0.0
        self._volume_at: tuple[SystemKey, float] | None = None  # the key the thumbs hold and when it next steps
        self._scroll = DragScroll(pointer, settings.scroll_gain, natural=settings.natural_scroll)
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
        if self._scroll.coast(now):
            self._show("Scrolling", now)
        if self._state is ControlState.SWIPE and self._swipes is not None:
            swipe = self._swipes.update(tracking.timestamp_ms, hand)
            if self._touch is None and now - self._touched_at > _AFTER_TOUCH_S:
                self._on_swipe(now, swipe)
        if hand is None:
            return self._no_hand(now)

        if now - self._last_seen > _LOST_CURSOR_S:
            self._cursor.pause()
        self._last_seen = now
        features = hand_features(hand)
        reading = self._classifier.read(hand, features)
        seen = reading.pose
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
            self._mouse(now, pose, held, reading=reading, features=features, anchor=anchor)
        elif self._state is ControlState.SWIPE:
            self._hold_page(now, hand, anchor, features, reading)
        if awake:
            self._volume(now, pose)
        progress = min(held / needed, 1.0) if goal is not None and needed > 0 else 0.0
        return self._status(now, pose=pose, progress=progress, goal=goal, features=features, anchor=anchor)

    def close(self) -> None:
        """Release any held button and let go of the mouse (called when tracking stops)."""
        self._cursor.release_button()
        self._pointer.close()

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

    def _no_hand(self, now: float) -> ControlStatus:
        self._hold.clear()
        self._speed.clear()
        self._volume_at = None
        self._let_go(now)
        gone = now - self._last_seen
        if gone > _LOST_S:
            self._cursor.release_button()
        if self._state is ControlState.MOUSE and gone > self._s.sleep_after_s:
            self._enter(ControlState.SLEEPING)
        return self._status(now)

    def _mouse(
        self, now: float, pose: Pose, held: float, *, reading: PoseReading, features: HandFeatures, anchor: Point
    ) -> None:
        seen = reading.pose
        if pose in _STILL and seen in _STILL:
            self._cursor.hold_still(features, reading)  # a fist ends a drag; no click until the fingers open again
        if pose is Pose.TWO_FINGERS:
            # V sign: the page follows the hand's height, after ``scroll_start_s`` (the hand settling into the pose)
            if seen is pose and held >= self._s.scroll_start_s and self._scroll.drag(now, anchor[1]):
                self._show("Scrolling", now)
            return
        self._let_go(now)
        if seen in _STILL:
            return  # one frame named a still pose only pauses the cursor: no move, no click, the button stays
        self._cursor.update(now, features, anchor, reading)
        if self._cursor.button is not None:
            self._scroll.stop()  # a click stops a page still scrolling, as a touch does

    def _hold_page(self, now: float, hand: Hand, anchor: Point, features: HandFeatures, reading: PoseReading) -> None:
        """Swipe mode: an index pinch takes hold of the page and moves it; let go in a flick, it keeps scrolling, or
        changes track when flicked sideways."""
        if reading.pose in _STILL:
            self._pinch.watch(features, reading)
            self._let_go(now)
            return
        if self._pinch.update(features, reading) is not MouseButton.LEFT:
            self._let_go(now)
            return
        x = anchor[0] if self._mirrored else 1.0 - anchor[0]
        where = (x * hand.aspect, anchor[1])
        if self._touch is None:
            self._scroll.stop()
            self._touch = _Touch(where, _palm(hand), where)
        touch = self._touch
        touch.now = where
        sideways, up_down = touch.travel()
        if not touch.scrolling and abs(up_down) > max(_TOUCH_SLOP, abs(sideways)):
            touch.scrolling = True
        if touch.scrolling and self._scroll.drag(now, anchor[1]):
            self._show("Scrolling", now)

    def _let_go(self, now: float) -> None:
        """The V sign or the pinch that held the page ended."""
        if self._scroll.dragging:
            self._scroll.release(now)
        if self._touch is None:
            return
        touch, self._touch = self._touch, None
        self._touched_at = now
        sideways, up_down = touch.travel()
        if not touch.scrolling and abs(sideways) > max(_FLICK_TRAVEL, _FLICK_SIDEWAYS * abs(up_down)):
            self._change_track(now, SystemKey.NEXT_TRACK if sideways > 0 else SystemKey.PREVIOUS_TRACK)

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
            self._change_track(now, _TRACKS[swipe.label])
        elif swipe.label in ("swipe_up", "swipe_down"):
            down = (swipe.label == "swipe_up") == self._s.natural_scroll  # natural: swipe up = scroll down
            key = SystemKey.NEXT_PAGE if down else SystemKey.PREVIOUS_PAGE
            if self._s.swipe_sends == "page":
                self._keys.tap(key)
            else:
                self._pointer.scroll((-1 if down else 1) * self._s.swipe_notches * NOTCH)
            self._show(_ACTION_NAMES[key], now)

    def _change_track(self, now: float, key: SystemKey) -> None:
        self._keys.tap(key)
        self._show(_ACTION_NAMES[key], now)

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
        self._pinch.reset()
        self._touch = None
        self._touched_at = -math.inf
        self._scroll.stop()
        self._volume_at = None
        self._speed.clear()
        if state is ControlState.SWIPE and self._swipes is not None:
            self._swipes.reset()
        self._state = state

    def _dominant(self, hands: tuple[Hand, ...]) -> Hand | None:
        return next((h for h in hands if h.handedness is self._s.dominant_hand), None)
