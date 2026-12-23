"""The swipe rule that looks at the movement (gestura.application.swipes), with a motion model that is told what to
say. One palm length is 0.09 image heights here (make_hand)."""

import numpy as np
import pytest

from gestura.application.gesture_recognition import NONE, Recognition
from gestura.application.swipes import StrokeSwipeDetector
from gestura.domain.features import MOTION_STEPS, POSE_SIZE
from handmaker import POINT, make_hand

FRAME_MS = 33
PALM = 0.09


class ToldModel:
    """Names the direction the hand moved in over the last frames, with the given confidence; else none."""

    classes = (NONE, "swipe_left", "swipe_right", "swipe_up", "swipe_down")
    input_shape = (MOTION_STEPS, POSE_SIZE)

    def __init__(self, confidence):
        self.confidence = confidence

    def predict(self, x):
        dx, dy = (x[0, -1, :2] - x[0, -8, :2]).tolist()
        probs = np.full(5, 0.0, np.float32)
        moving = max(abs(dx), abs(dy)) > 0.15
        k = (2 if dx > 0 else 1) if abs(dx) > abs(dy) else (4 if dy > 0 else 3)
        probs[k if moving else 0] = self.confidence if moving else 1.0
        probs[0] = 1.0 - probs[1:].sum()
        return probs[None]


class Hand:
    """Moves a pointing hand about and keeps what was found."""

    def __init__(self, confidence=0.97, detector=None):
        self.detector = detector or StrokeSwipeDetector(ToldModel(confidence), mirrored=True)
        self.at = np.array([0.5, 0.5])
        self.t = 0
        self.found: list[Recognition] = []
        self.rest(2.0)

    def frame(self):
        self.t += FRAME_MS
        if (r := self.detector.update(self.t, make_hand(extended=POINT, image_xy=tuple(self.at.tolist())))) is not None:
            self.found.append(r)

    def rest(self, seconds):
        for _ in range(round(seconds * 1000 / FRAME_MS)):
            self.frame()

    def move(self, dx, dy, seconds):
        """``dx``, ``dy`` in palm lengths, starting and stopping gently as a hand does."""
        start, n = self.at.copy(), max(2, round(seconds * 1000 / FRAME_MS))
        for k in range(1, n + 1):
            u = k / n
            self.at = start + np.array([dx, dy]) * PALM * (u**3 * (10 - 15 * u + 6 * u * u))
            self.frame()

    @property
    def labels(self):
        return [r.label.removeprefix("swipe_") for r in self.found]


DIRECTIONS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}


@pytest.mark.parametrize("name", DIRECTIONS)
def test_a_swipe_the_model_is_not_sure_of_counts_once(name):
    dx, dy = DIRECTIONS[name]
    hand = Hand(confidence=0.6)
    hand.move(1.2 * dx, 1.2 * dy, 0.35)
    hand.rest(0.2)
    hand.move(-1.2 * dx, -1.2 * dy, 0.5)  # the hand comes back
    hand.rest(1.0)
    assert hand.labels == [name]


def test_the_movement_alone_is_never_enough():
    hand = Hand(confidence=0.2)
    hand.move(0, -1.5, 0.3)
    hand.rest(0.5)
    assert hand.labels == []


def test_the_surer_the_model_the_smaller_the_swipe_can_be():
    found = {}
    for confidence in (0.35, 0.8, 0.97):
        for travel, seconds in ((0.25, 0.4), (0.4, 0.3), (1.0, 0.35)):
            hand = Hand(confidence)
            hand.move(travel, 0, seconds)
            hand.rest(0.5)
            found[confidence, travel] = hand.labels
    assert [k for k, v in found.items() if v == ["right"]] == [
        (0.35, 1.0), (0.8, 0.4), (0.8, 1.0), (0.97, 0.25), (0.97, 0.4), (0.97, 1.0),
    ]  # fmt: skip


def test_up_then_down_both_count_without_waiting():
    hand = Hand(confidence=0.97)
    hand.move(0, -1.0, 0.3)
    hand.rest(0.15)
    hand.move(0, 1.0, 0.45)  # back home: not a swipe
    hand.rest(0.3)
    hand.move(0, 1.0, 0.3)
    hand.rest(0.15)
    hand.move(0, -1.0, 0.45)
    hand.rest(0.5)
    assert hand.labels == ["up", "down"]


def test_the_way_back_of_a_stroke_that_did_not_count_does_not_count_either():
    hand = Hand(confidence=0.6)
    hand.move(0, -1.2, 1.4)  # raised slowly
    hand.rest(0.3)
    hand.move(0, 1.2, 0.35)  # dropped quickly
    hand.rest(1.0)
    assert hand.labels == []


def test_a_swipe_that_goes_well_past_home_counts():
    hand = Hand(confidence=0.97)
    hand.move(0, -0.8, 0.3)
    hand.rest(0.3)
    hand.move(0, 2.0, 0.4)
    hand.rest(0.5)
    assert hand.labels == ["up", "down"]


def test_swipes_in_a_row():
    hand = Hand(confidence=0.97)
    for _ in range(5):
        hand.move(-1.0, 0, 0.25)
        hand.move(1.0, 0, 0.35)
    hand.rest(0.5)
    assert hand.labels == ["left"] * 5


def test_a_dip_before_going_up_is_not_a_swipe_down():
    hand = Hand(confidence=0.97)
    hand.move(0, 0.24, 0.25)
    hand.move(0, -1.2, 0.35)
    hand.rest(0.5)
    assert hand.labels == ["up"]


def test_a_slow_movement_is_not_a_swipe():
    hand = Hand(confidence=0.3)
    for k in range(6):
        hand.move(1.2 * (-1) ** k, 0.3, 1.2)
    assert hand.labels == []


def test_the_gate_must_have_been_held():
    class Gate:
        open = False

        def update(self, t_ms, hand): ...
        def reset(self): ...
        def swiped(self, t_ms): ...
        def held(self, t_ms):
            return self.open

    gate = Gate()
    hand = Hand(detector=StrokeSwipeDetector(ToldModel(0.97), mirrored=True, gate=gate))
    hand.move(1.0, 0, 0.3)
    hand.rest(2.0)
    assert hand.labels == []
    gate.open = True
    hand.move(-1.0, 0, 0.3)
    hand.rest(0.5)
    assert hand.labels == ["left"]
