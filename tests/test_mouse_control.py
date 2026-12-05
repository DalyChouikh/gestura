import dataclasses

import pytest

from gestura.application.mouse_control import ControlState, MouseController, map_to_region, region_in_image
from gestura.core.settings import ControlSettings
from gestura.domain.gestures import RulePoseClassifier
from gestura.domain.hand import Handedness, Landmark, TrackingResult
from gestura.domain.ports import MouseButton
from handmaker import FIST, OPEN, POINT, make_hand

FPS = 30


class RecordingPointer:
    def __init__(self):
        self.events = []

    def move_to(self, x, y):
        self.events.append(("move", round(x, 3), round(y, 3)))

    def press(self, button):
        self.events.append(("press", button))

    def release(self, button):
        self.events.append(("release", button))

    def clicks(self):
        return [e for e in self.events if e[0] != "move"]


class Harness:
    def __init__(self, *, enabled=True, mirrored=True, **settings):
        self.pointer = RecordingPointer()
        self.settings = ControlSettings(enabled_on_start=enabled, wake_hold_s=0.5, sleep_after_s=1.0, **settings)
        self.ctrl = MouseController(self.settings, self.pointer, RulePoseClassifier(), mirrored=mirrored)
        self.t_ms = 0

    def feed(self, *hands, seconds=1 / FPS):
        status = None
        for _ in range(max(1, round(seconds * FPS))):
            self.t_ms += 1000 // FPS
            status = self.ctrl.update(TrackingResult(self.t_ms, hands, 5.0))
        return status

    def wake(self):
        status = self.feed(make_hand(extended=OPEN), seconds=0.6)
        assert status.state is ControlState.ARMED
        return status


def test_disabled_sends_nothing():
    h = Harness(enabled=False)
    status = h.feed(make_hand(extended=OPEN), seconds=2)
    assert status.state is ControlState.DISABLED
    assert h.pointer.events == []


def test_wake_requires_holding_an_open_palm():
    h = Harness()
    status = h.feed(make_hand(extended=OPEN), seconds=0.25)
    assert status.state is ControlState.SLEEPING
    assert 0.3 < status.wake_progress < 0.8
    assert h.feed(make_hand(extended=FIST)).wake_progress == 0  # interrupting resets the hold
    assert h.pointer.events == []
    h.wake()
    assert h.pointer.events, "cursor moves once armed"


def test_index_pinch_is_left_click_and_drag():
    h = Harness()
    h.wake()
    h.feed(make_hand(extended=OPEN, pinch="index"), seconds=0.2)
    h.feed(make_hand(extended=OPEN, pinch="index", image_xy=(0.6, 0.5)), seconds=0.2)  # drag while held
    h.feed(make_hand(extended=OPEN))
    assert h.pointer.clicks() == [("press", MouseButton.LEFT), ("release", MouseButton.LEFT)]


def test_middle_pinch_is_right_click():
    h = Harness()
    h.wake()
    status = h.feed(make_hand(extended=OPEN, pinch="middle"), seconds=0.1)
    assert status.button is MouseButton.RIGHT
    h.feed(make_hand(extended=OPEN))
    assert h.pointer.clicks() == [("press", MouseButton.RIGHT), ("release", MouseButton.RIGHT)]


def test_losing_the_hand_sleeps_and_releases():
    h = Harness()
    h.wake()
    h.feed(make_hand(extended=OPEN, pinch="index"))
    assert h.feed(seconds=0.5).state is ControlState.ARMED  # short dropout is tolerated
    status = h.feed(seconds=0.7)
    assert status.state is ControlState.SLEEPING
    assert h.pointer.clicks() == [("press", MouseButton.LEFT), ("release", MouseButton.LEFT)]


def test_disabling_releases_held_button():
    h = Harness()
    h.wake()
    h.feed(make_hand(extended=OPEN, pinch="index"))
    h.ctrl.set_enabled(False)
    assert h.feed(make_hand(extended=OPEN, pinch="index")).state is ControlState.DISABLED
    assert h.pointer.clicks()[-1] == ("release", MouseButton.LEFT)


def test_only_the_dominant_hand_controls():
    h = Harness(dominant_hand=Handedness.LEFT)
    status = h.feed(make_hand(extended=OPEN, handedness=Handedness.RIGHT), seconds=1)
    assert status.state is ControlState.SLEEPING
    assert h.pointer.events == []


def test_cursor_follows_hand_and_respects_mirroring():
    h = Harness()
    h.wake()
    h.feed(make_hand(extended=POINT, image_xy=(0.8, 0.5)), seconds=1)
    x_right = h.pointer.events[-1][1]
    h.feed(make_hand(extended=POINT, image_xy=(0.2, 0.5)), seconds=1)
    assert x_right > 0.95
    assert h.pointer.events[-1][1] < 0.05

    unmirrored = Harness(mirrored=False)
    unmirrored.wake()
    unmirrored.feed(make_hand(extended=POINT, image_xy=(0.8, 0.5)), seconds=1)
    assert unmirrored.pointer.events[-1][1] < 0.05


def test_close_releases_button():
    h = Harness()
    h.wake()
    h.feed(make_hand(extended=OPEN, pinch="index"))
    h.ctrl.close()
    assert h.pointer.clicks()[-1] == ("release", MouseButton.LEFT)


def test_region_mapping_and_display():
    s = ControlSettings(region_left=0.2, region_right=0.8, region_top=0.1, region_bottom=0.6)
    assert map_to_region(0.5, 0.35, s) == pytest.approx((0.5, 0.5))
    assert map_to_region(0.0, 1.0, s) == (0.0, 1.0)
    assert region_in_image(s, mirrored=True) == (0.2, 0.1, 0.8, 0.6)
    assert region_in_image(s, mirrored=False) == pytest.approx((0.2, 0.1, 0.8, 0.6))


def test_cursor_follows_the_index_tip_not_the_knuckle():
    h = Harness()
    h.wake()
    h.feed(make_hand(extended=POINT), seconds=1)
    pointing_y = h.pointer.events[-1][2]
    h.feed(make_hand(extended=frozenset({"thumb"})), seconds=1)  # same knuckle, index curled down
    assert h.pointer.events[-1][2] > pointing_y + 0.1


def test_pinching_does_not_move_the_cursor():
    """A real pinch also pulls the index tip towards the thumb; the cursor must stay on its target."""
    h = Harness()
    h.wake()
    h.feed(make_hand(extended=OPEN), seconds=1)
    before = h.pointer.events[-1][1:]
    pinch = make_hand(extended=OPEN, pinch="index")
    pulled = pinch.landmarks.copy()
    pulled[Landmark.INDEX_TIP, :2] += (-0.04, 0.05)
    status = h.feed(dataclasses.replace(pinch, landmarks=pulled), seconds=0.5)
    assert status.button is MouseButton.LEFT
    assert h.pointer.events[-1][1:] == pytest.approx(before, abs=1e-3)


def test_pinch_guard_must_not_be_below_release_threshold():
    with pytest.raises(ValueError, match="pinch_guard"):
        ControlSettings(pinch_off=0.45, pinch_guard=0.4)
