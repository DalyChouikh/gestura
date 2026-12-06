"""Live gesture recognition with the trained models: a pose per frame, and swipes from the last moments of movement.

The inputs are computed by ``gestura.domain.features``, exactly as in training. The same classes run in the app and
in ``tools/evaluate_models.py``, so the evaluation numbers describe what the app does.

Swipe decisions, measured by replaying recordings the model never trained on (docs/DIFFICULTIES.md):
- a swipe counts when the model gives it at least ``threshold`` probability;
- after a swipe, the next one needs the model to have said "none" in between (re-arming) and ``cooldown_ms`` to
  have passed. Without re-arming, the end of the same movement, still inside the next window, counted again;
- for ``opposite_ms`` after a swipe, the opposite direction doesn't count: bringing the hand back is the same
  movement as a swipe the other way, and was most of the swipes nobody made.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np

from gestura.domain.features import MOTION_SECONDS, POSE_SIZE, motion_window, pose_vector
from gestura.domain.hand import NUM_LANDMARKS, FloatArray, Hand
from gestura.domain.ports import GestureClassifier

NONE = "none"  # the motion model's "no swipe" class
OPPOSITE = {
    "swipe_left": "swipe_right",
    "swipe_right": "swipe_left",
    "swipe_up": "swipe_down",
    "swipe_down": "swipe_up",
}
_MISSING = np.full((NUM_LANDMARKS, 3), np.nan, np.float32)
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


class SwipeDetector:
    """Feed it every frame; it returns a swipe when one has just been made."""

    def __init__(
        self,
        model: GestureClassifier,
        *,
        mirrored: bool,
        threshold: float = 0.9,
        cooldown_ms: float = 800.0,
        opposite_ms: float = 0.0,
    ) -> None:
        steps = model.input_shape[0] if model.input_shape else 0
        _check(model, (steps, POSE_SIZE), "motion")
        if NONE not in model.classes:
            raise ValueError(f"the motion model has no {NONE!r} class")
        if not 0 < threshold <= 1 or cooldown_ms < 0 or opposite_ms < 0:
            raise ValueError("threshold must be in (0, 1], cooldown_ms and opposite_ms >= 0")
        self._model = model
        self._mirrored = mirrored
        self._threshold = threshold
        self._cooldown_ms = cooldown_ms
        self._opposite_ms = opposite_ms
        self._frames: deque[tuple[int, FloatArray]] = deque()
        self._aspect = 1.0
        self._last_swipe_ms = -np.inf
        self._last_label = ""
        self._armed = True

    def reset(self) -> None:
        self._frames.clear()
        self._last_swipe_ms = -np.inf
        self._last_label = ""
        self._armed = True

    def update(self, t_ms: int, hand: Hand | None) -> Recognition | None:
        """The frame at ``t_ms`` (increasing) with the tracked hand, or None when no hand was found."""
        if self._frames and t_ms <= self._frames[-1][0]:
            raise ValueError("frame times must increase")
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
        self._last_swipe_ms = t_ms
        self._last_label = label
        return Recognition(label, float(probs[best]))
