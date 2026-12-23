"""Is the thumb touching a fingertip? The decision behind every click and drag.

Two witnesses, neither good enough alone (docs/DIFFICULTIES.md, 2026-12-23):
- the distance between the two fingertips in the image. It is precise when the hand faces the camera, but grows when
  the hand turns. A pointing hand also rests its thumb near the middle fingertip (0.24-0.38 palm lengths), as close
  as some real right clicks;
- the trained pose model. It knows a pinch from a point at any angle, but names about one frame in twenty wrong.

So the distance that counts as touching depends on how likely the model finds that pinch: nearly nothing when it says
no, a generous one when it is sure. The right click asks more of the model than the left one, because pointing looks
like it and a context menu nobody asked for is worse than a pinch made again.

Without a model (the rules used by the tools and some tests), the limit is ``pinch_on``, as before.
"""

from __future__ import annotations

from dataclasses import dataclass

from gestura.core.settings import ControlSettings
from gestura.domain.geometry import HandFeatures
from gestura.domain.gestures import Pose, PoseReading
from gestura.domain.ports import MouseButton


@dataclass(frozen=True, slots=True)
class _Limits:
    """The touch distance (palm lengths) allowed when the model says no, and when it is certain."""

    doubted: float
    certain: float


_LIMITS = {
    MouseButton.LEFT: _Limits(0.14, 0.40),
    MouseButton.RIGHT: _Limits(0.02, 0.38),
}
_POSE = {MouseButton.LEFT: Pose.PINCH_INDEX, MouseButton.RIGHT: Pose.PINCH_MIDDLE}
#: Under this distance the fingertips overlap in the image: one frame is enough for a left click.
_CONTACT = 0.20
_PRESS_FRAMES = 2
_RELEASE_FRAMES = 2


def _touch(f: HandFeatures, button: MouseButton) -> float:
    return f.touch_index if button is MouseButton.LEFT else f.touch_middle


class _Pinch:
    """One finger's pinch, with memory: a press needs up to two frames, and so does a release, so one bad frame
    neither clicks nor drops what is being dragged."""

    def __init__(self, button: MouseButton, on: float, off: float) -> None:
        self._button = button
        self._on, self._gap = on, off - on
        self.reset()

    def reset(self) -> None:
        self.active = False
        self._streak = 0

    def update(self, features: HandFeatures, reading: PoseReading) -> bool:
        touch, limit = _touch(features, self._button), self._limit(reading)
        if self.active:
            opened = touch > limit + self._gap
            # The model may lose a pinch while it moves; fingertips that still overlap haven't let go.
            self._streak = self._streak + 1 if opened and touch > _CONTACT else 0
            if self._streak >= _RELEASE_FRAMES:
                self.reset()
            return self.active
        self._streak = self._streak + 1 if touch < limit else 0
        clear = self._button is MouseButton.LEFT and touch < _CONTACT and not self._other_is_likelier(reading)
        if self._streak >= (1 if clear or reading.chance(_POSE[self._button]) is None else _PRESS_FRAMES):
            self.active, self._streak = True, 0
        return self.active

    def _other_is_likelier(self, reading: PoseReading) -> bool:
        """The model sees the other pinch: give it the second frame it needs, then the detector compares them."""
        return any((reading.chance(pose) or 0.0) > 0.5 for b, pose in _POSE.items() if b is not self._button)

    def _limit(self, reading: PoseReading) -> float:
        chance = reading.chance(_POSE[self._button])
        if chance is None:
            return self._on
        limits = _LIMITS[self._button]
        return limits.doubted + (limits.certain - limits.doubted) * chance


class PinchDetector:
    """Both pinches of the mouse hand. ``held`` is the one that counts."""

    def __init__(self, settings: ControlSettings) -> None:
        self._pinches = {b: _Pinch(b, settings.pinch_on, settings.pinch_off) for b in MouseButton}
        self._held: MouseButton | None = None
        self._blocked = False

    @property
    def held(self) -> MouseButton | None:
        return self._held

    def update(self, features: HandFeatures, reading: PoseReading) -> MouseButton | None:
        """The button held in this frame. The first pinch keeps it until it opens, whatever the other finger does."""
        active = [b for b, p in self._pinches.items() if p.update(features, reading)]
        if self._blocked:
            self._blocked = bool(active)
        elif self._held not in active:
            self._held = min(active, key=lambda b: self._doubt(features, reading, b), default=None)
        return self._held

    def block(self) -> None:
        """Let go, and ignore pinches until the fingers have opened (a fist also folds the thumb over the index)."""
        self._held = None
        self._blocked = any(p.active for p in self._pinches.values())

    def watch(self, features: HandFeatures, reading: PoseReading) -> None:
        """A frame in a pose that never clicks: keep track of the fingers, so ``block`` knows when they open."""
        for p in self._pinches.values():
            p.update(features, reading)
        self.block()

    def reset(self) -> None:
        for p in self._pinches.values():
            p.reset()
        self._held, self._blocked = None, False

    @staticmethod
    def _doubt(features: HandFeatures, reading: PoseReading, button: MouseButton) -> float:
        """When both fingertips are near the thumb: the lower, the more likely this one was meant."""
        return _touch(features, button) - 0.3 * (reading.chance(_POSE[button]) or 0.0)
