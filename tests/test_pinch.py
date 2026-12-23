"""When the thumb touches a fingertip (gestura.application.pinch)."""

import pytest

from gestura.application.pinch import PinchDetector
from gestura.core.settings import ControlSettings
from gestura.domain.geometry import HandFeatures
from gestura.domain.gestures import Pose, PoseReading
from gestura.domain.ports import MouseButton

LEFT, RIGHT = MouseButton.LEFT, MouseButton.RIGHT


def fingers(index=1.0, middle=1.0):
    return HandFeatures(index, middle, (False, True, False, False, False), touch_index=index, touch_middle=middle)


def model(pose, chance=0.97):
    others = {p: (1 - chance) / 8 for p in Pose if p is not pose and p is not Pose.NONE}
    return PoseReading(pose, others | {pose: chance})


def feed(detector, features, reading, frames):
    return [detector.update(features, reading) for _ in range(frames)][-1]


@pytest.fixture
def detector():
    return PinchDetector(ControlSettings())


def test_a_pinch_seen_from_the_side_counts_when_the_model_is_sure(detector):
    """The fingertips look apart when the hand turns; the distance alone missed 4 of 9 recorded pinches."""
    assert feed(detector, fingers(index=0.33), model(Pose.PINCH_INDEX), 3) is LEFT
    detector.reset()
    assert feed(detector, fingers(middle=0.33), model(Pose.PINCH_MIDDLE), 3) is RIGHT


def test_pointing_never_right_clicks_with_the_thumb_resting_by_the_middle_finger(detector):
    assert feed(detector, fingers(index=0.9, middle=0.24), model(Pose.POINT), 30) is None
    assert feed(detector, fingers(index=0.9, middle=0.10), model(Pose.POINT), 30) is None


def test_the_model_alone_does_not_click(detector):
    assert feed(detector, fingers(index=0.7, middle=0.8), model(Pose.PINCH_INDEX, 0.99), 10) is None


def test_fingertips_that_overlap_click_even_when_the_model_hesitates(detector):
    assert feed(detector, fingers(index=0.08), model(Pose.POINT), 1) is LEFT


def test_an_unclear_pinch_needs_two_frames(detector):
    assert detector.update(fingers(index=0.33), model(Pose.PINCH_INDEX)) is None
    assert detector.update(fingers(index=0.33), model(Pose.PINCH_INDEX)) is LEFT


def test_the_first_pinch_keeps_the_button(detector):
    assert feed(detector, fingers(index=0.1), model(Pose.PINCH_INDEX), 2) is LEFT
    assert feed(detector, fingers(index=0.1, middle=0.1), model(Pose.PINCH_MIDDLE), 5) is LEFT
    assert feed(detector, fingers(index=0.9, middle=0.1), model(Pose.PINCH_MIDDLE), 5) is RIGHT


def test_both_fingertips_near_the_thumb_the_model_decides(detector):
    assert feed(detector, fingers(index=0.13, middle=0.12), model(Pose.PINCH_MIDDLE), 2) is RIGHT


def test_after_a_block_the_fingers_must_open_first(detector):
    detector.watch(fingers(index=0.1), model(Pose.FIST))
    assert feed(detector, fingers(index=0.1), model(Pose.PINCH_INDEX), 5) is None
    feed(detector, fingers(), model(Pose.POINT), 3)
    assert feed(detector, fingers(index=0.1), model(Pose.PINCH_INDEX), 2) is LEFT


def test_without_a_model_the_settings_decide(detector):
    s = ControlSettings()
    rules = PoseReading(Pose.POINT)
    assert detector.update(fingers(index=s.pinch_on + 0.01), rules) is None
    assert detector.update(fingers(index=s.pinch_on - 0.01), rules) is LEFT
    assert feed(detector, fingers(index=s.pinch_off - 0.01), rules, 5) is LEFT
    assert feed(detector, fingers(index=s.pinch_off + 0.01), rules, 2) is None
