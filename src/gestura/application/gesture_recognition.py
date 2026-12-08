"""Live gesture recognition with the trained models: a pose per frame, and swipes from the last moments of movement.

The inputs are computed by ``gestura.domain.features``, exactly as in training. The same classes run in the app and
in ``tools/evaluate_models.py``, so the evaluation numbers describe what the app does.

Swipe decisions, measured by replaying recordings the model never trained on (docs/DIFFICULTIES.md):
- a swipe counts when the model gives it at least ``threshold`` probability (0.95 by default);
- after a swipe, the next one needs the model to have said "none" in between (re-arming) and ``cooldown_ms`` to
  have passed. Without re-arming, the end of the same movement, still inside the next window, counted again;
- for ``opposite_ms`` (2 s by default) after a swipe, the opposite direction doesn't count: bringing the hand back is
  the same movement as a swipe the other way, and was most of the swipes nobody made;
- with a ``PoseGate``, a swipe counts only if the hand held one of the swipe poses (index up) just before it. Swipes
  nobody made were real swipe-sized movements, so only a sign of intent separates them (docs/DIFFICULTIES.md,
  2026-12-07).
"""

from __future__ import annotations

from collections import deque
from collections.abc import Collection
from dataclasses import dataclass

import numpy as np

from gestura.domain.features import MOTION_SECONDS, MOTION_STEPS, POSE_SIZE, motion_window, pose_vector
from gestura.domain.hand import NUM_LANDMARKS, FloatArray, Hand
from gestura.domain.ports import GestureClassifier

NONE = "none"  # the motion model's "no swipe" class
OPPOSITE = {
    "swipe_left": "swipe_right",
    "swipe_right": "swipe_left",
    "swipe_up": "swipe_down",
    "swipe_down": "swipe_up",
}
#: Poses that arm the swipe gate: the index up, the other fingers not open. Swipes are made pointing, and a held point
#: drifts into the middle pinch's shape (the middle finger half open, the thumb near its tip) or, before up swipes, the
#: index pinch's: one participant's did within an hour, and the gate missed 40 of 67 swipes (docs/DIFFICULTIES.md,
#: round 10).
SWIPE_POSES = ("point", "pinch_middle", "pinch_index")
#: The swipe rule's defaults, chosen on round 12 (docs/DIFFICULTIES.md, 2026-12-08): at 0.9 with no opposite rule,
#: slow sweeps of a pointing hand (probability 0.90-0.93) and the hand coming back counted as swipes. They were chosen
#: while looking at the test recordings, so they are checked on new test recordings recorded before evaluating them.
SWIPE_THRESHOLD = 0.95
OPPOSITE_MS = 2000.0
_MISSING = np.full((NUM_LANDMARKS, 3), np.nan, np.float32)
_KNUCKLES = [5, 9, 13, 17]  # the knuckle centre: where the hand is, whatever the fingers do
_HISTORY_MARGIN_MS = 300  # frames kept beyond the window, for interpolating at its start


def _check(model: GestureClassifier, shape: tuple[int, ...], what: str) -> None:
    if tuple(model.input_shape) != shape:
        raise ValueError(f"the {what} model takes inputs of shape {model.input_shape}, Gestura gives {shape}")


@dataclass(frozen=True, slots=True)
class Recognition:
    label: str
    confidence: float


class PoseRecognizer:
    """Names one hand's pose."""

    def __init__(self, model: GestureClassifier, *, mirrored: bool) -> None:
        _check(model, (POSE_SIZE,), "pose")
        self._model = model
        self._mirrored = mirrored

    def recognize(self, hand: Hand) -> Recognition:
        x = pose_vector(hand.landmarks, hand.aspect, hand.handedness, mirrored=self._mirrored)
        probs = self._model.predict(x[None])[0]
        best = int(probs.argmax())
        return Recognition(self._model.classes[best], float(probs[best]))

    def recognize_all(self, hands: list[Hand]) -> list[Recognition]:
        """Several hands at once (faster than one by one)."""
        if not hands:
            return []
        x = np.stack([pose_vector(h.landmarks, h.aspect, h.handedness, mirrored=self._mirrored) for h in hands])
        probs = self._model.predict(x)
        best = probs.argmax(axis=1)
        return [Recognition(self._model.classes[b], float(p[b])) for b, p in zip(best, probs, strict=True)]


class PoseGate:
    """Did the hand hold one of ``poses`` just before now? Feed it every frame; ``held(t_ms)`` is True when, within
    ``lookback_ms`` before ``t_ms``, some span of ``hold_ms`` (at least 80% of it covered by frames with a hand) had
    the pose model name one of ``poses``, at ``confidence`` or more, in at least ``share`` of those frames.

    With ``still``, the hand must also have been still in that span: its knuckle centre inside a box of ``still``
    (image fraction, both axes). With ``keep_ms``, the gate stays open that long after each swipe that counted
    (``swiped``), so swipes in a row, the hand coming back between them, count without holding still each time.

    The pose is checked before the swipe, not during it: the pose model reads moving hands badly (0.6% of the frames
    of open-hand swipes were named open palm), and a held, still pointing hand was named point in 100% of them.
    """

    def __init__(
        self,
        recognizer: PoseRecognizer,
        poses: Collection[str] = SWIPE_POSES,
        *,
        lookback_ms: float = 1500.0,
        hold_ms: float = 300.0,
        share: float = 0.8,
        confidence: float = 0.0,
        still: float | None = None,
        keep_ms: float = 0.0,
    ) -> None:
        if isinstance(poses, str) or not poses:
            raise ValueError("poses must be a collection of pose names, not empty")
        if lookback_ms <= 0 or hold_ms <= 0 or not 0 < share <= 1 or not 0 <= confidence <= 1:
            raise ValueError("lookback_ms and hold_ms > 0, share in (0, 1], confidence in [0, 1]")
        if (still is not None and still <= 0) or keep_ms < 0:
            raise ValueError("still > 0 (or None), keep_ms >= 0")
        self._recognizer = recognizer
        self.poses = frozenset(poses)
        self._lookback_ms = lookback_ms
        self._hold_ms = hold_ms
        self._share = share
        self._confidence = confidence
        self._still = still
        self._keep_ms = keep_ms
        self._last_swipe_ms = -np.inf
        # (time, named one of the poses, knuckle centre x, y), frames with a hand only
        self._frames: deque[tuple[int, bool, float, float]] = deque()

    def reset(self) -> None:
        self._frames.clear()
        self._last_swipe_ms = -np.inf

    def update(self, t_ms: int, hand: Hand | None) -> None:
        if hand is not None:
            r = self._recognizer.recognize(hand)
            x, y = hand.landmarks[_KNUCKLES, :2].mean(axis=0)
            self._frames.append((t_ms, r.label in self.poses and r.confidence >= self._confidence, float(x), float(y)))
        while self._frames and t_ms - self._frames[0][0] > self._lookback_ms:
            self._frames.popleft()

    def swiped(self, t_ms: int) -> None:
        """A swipe counted at ``t_ms``: with ``keep_ms``, the gate stays open after it."""
        self._last_swipe_ms = t_ms

    def held(self, t_ms: int) -> bool:
        if t_ms - self._last_swipe_ms <= self._keep_ms:
            return True
        frames = [f for f in self._frames if t_ms - self._lookback_ms <= f[0] <= t_ms]
        first = 0
        named = 0  # frames named the pose in frames[first : last + 1], a span of at most hold_ms
        for last, (t, ok, _, _) in enumerate(frames):
            named += ok
            while t - frames[first][0] > self._hold_ms:
                named -= frames[first][1]
                first += 1
            n = last - first + 1
            if (
                t - frames[first][0] >= 0.8 * self._hold_ms
                and named >= self._share * n
                and self._is_still(frames[first : last + 1])
            ):
                return True
        return False

    def _is_still(self, span: list[tuple[int, bool, float, float]]) -> bool:
        if self._still is None:
            return True
        xy = np.array([(x, y) for _, _, x, y in span])
        return bool((xy.max(axis=0) - xy.min(axis=0)).max() < self._still)


class SwipeDetector:
    """Feed it every frame; it returns a swipe when one has just been made."""

    def __init__(
        self,
        model: GestureClassifier,
        *,
        mirrored: bool,
        threshold: float = SWIPE_THRESHOLD,
        cooldown_ms: float = 800.0,
        opposite_ms: float = OPPOSITE_MS,
        gate: PoseGate | None = None,
    ) -> None:
        _check(model, (MOTION_STEPS, POSE_SIZE), "motion")
        if NONE not in model.classes:
            raise ValueError(f"the motion model has no {NONE!r} class")
        if not 0 < threshold <= 1 or cooldown_ms < 0 or opposite_ms < 0:
            raise ValueError("threshold must be in (0, 1], cooldown_ms and opposite_ms >= 0")
        self._model = model
        self._mirrored = mirrored
        self._threshold = threshold
        self._cooldown_ms = cooldown_ms
        self._opposite_ms = opposite_ms
        self._gate = gate
        self._frames: deque[tuple[int, FloatArray]] = deque()
        self._aspect = 1.0
        self._last_swipe_ms = -np.inf
        self._last_label = ""
        self._armed = True

    def reset(self) -> None:
        self._frames.clear()
        if self._gate is not None:
            self._gate.reset()
        self._last_swipe_ms = -np.inf
        self._last_label = ""
        self._armed = True

    def update(self, t_ms: int, hand: Hand | None) -> Recognition | None:
        """The frame at ``t_ms`` (increasing) with the tracked hand, or None when no hand was found."""
        if self._frames and t_ms <= self._frames[-1][0]:
            raise ValueError("frame times must increase")
        if self._gate is not None:
            self._gate.update(t_ms, hand)
        if hand is not None:
            self._aspect = hand.aspect
        self._frames.append((t_ms, hand.landmarks if hand is not None else _MISSING))
        while t_ms - self._frames[0][0] > MOTION_SECONDS * 1000 + _HISTORY_MARGIN_MS:
            self._frames.popleft()
        times = np.fromiter((t for t, _ in self._frames), np.int64, len(self._frames))
        points = np.stack([p for _, p in self._frames])
        window = motion_window(times, points, float(t_ms), self._aspect, mirrored=self._mirrored)
        if window is None:
            return None
        probs = self._model.predict(window[None])[0]
        best = int(probs.argmax())
        label = self._model.classes[best]
        if label == NONE:
            self._armed = True
            return None
        since = t_ms - self._last_swipe_ms
        if not self._armed or probs[best] < self._threshold or since < self._cooldown_ms:
            return None
        self._armed = False  # this movement is used up, whether it counts or not
        if label == OPPOSITE.get(self._last_label) and since < self._opposite_ms:
            return None  # the hand coming back after the last swipe
        if self._gate is not None and not self._gate.held(t_ms):
            return None  # a swipe-like movement made without holding a swipe pose first
        self._last_swipe_ms = t_ms
        self._last_label = label
        if self._gate is not None:
            self._gate.swiped(t_ms)
        return Recognition(label, float(probs[best]))
