"""The cursor between two camera frames (gestura.infrastructure.smooth_pointer)."""

import time

import pytest

from gestura.domain.ports import MouseButton
from gestura.infrastructure.smooth_pointer import SmoothPointer
from test_mouse_control import RecordingPointer


def moves(pointer):
    return [e[1:] for e in pointer.events if e[0] == "move"]


def test_the_cursor_travels_to_the_target_in_small_steps():
    inner = RecordingPointer()
    smooth = SmoothPointer(inner, start=False)
    smooth.move_to(0.2, 0.2)
    smooth.step(time.perf_counter())
    smooth.move_to(0.4, 0.3)
    now = time.perf_counter()
    going = [smooth.step(now + k / 144) for k in range(60)]
    xs = [x for x, _ in moves(inner)]
    assert going[0]
    assert not going[-1]
    assert xs == sorted(xs), "no overshoot"
    assert moves(inner)[-1] == pytest.approx((0.4, 0.3), abs=1e-3)
    assert len(set(xs)) > 5


def test_a_button_acts_exactly_at_the_target():
    inner = RecordingPointer()
    smooth = SmoothPointer(inner, start=False)
    smooth.move_to(0.2, 0.2)
    smooth.move_to(0.8, 0.5, (3.0, 0.0))
    smooth.press(MouseButton.LEFT)
    assert inner.events[-2:] == [("move", 0.8, 0.5), ("press", MouseButton.LEFT)]
    smooth.step(time.perf_counter() + 0.2)
    assert moves(inner)[-1] == (0.8, 0.5), "and nothing moves it afterwards"


def test_the_thread_moves_the_cursor_and_ends_with_close():
    inner = RecordingPointer()
    smooth = SmoothPointer(inner)
    smooth.move_to(0.1, 0.1)
    smooth.move_to(0.6, 0.6)
    deadline = time.perf_counter() + 2.0
    while (not moves(inner) or moves(inner)[-1] != (0.6, 0.6)) and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert moves(inner)[-1] == (0.6, 0.6)
    smooth.close()
    assert not smooth._thread.is_alive()
