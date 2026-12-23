"""Scrolling by dragging (gestura.application.scrolling)."""

import pytest

from gestura.application.scrolling import DragScroll
from test_mouse_control import RecordingPointer

DT = 1 / 30


def scrolled(pointer):
    return sum(e[1] for e in pointer.events if e[0] == "scroll")


def drag(scroll, start, end, seconds, t0=0.0):
    frames = round(seconds / DT)
    for k in range(frames + 1):
        scroll.drag(t0 + k * DT, start + (end - start) * k / frames)
    return t0 + seconds


def coast(scroll, t, seconds=3.0):
    for k in range(1, round(seconds / DT)):
        scroll.coast(t + k * DT)


def test_the_page_follows_the_hand():
    pointer = RecordingPointer()
    drag(DragScroll(pointer, 1000.0, natural=True), 0.6, 0.4, 1.0)
    assert scrolled(pointer) == pytest.approx(-200, abs=25)  # hand up: scroll down, as on a phone
    pointer = RecordingPointer()
    drag(DragScroll(pointer, 1000.0, natural=False), 0.6, 0.4, 1.0)
    assert scrolled(pointer) == pytest.approx(200, abs=25)


def test_a_flick_keeps_the_page_going_then_stops():
    pointer = RecordingPointer()
    scroll = DragScroll(pointer, 4000.0, natural=True)
    t = drag(scroll, 0.6, 0.4, 0.2)
    at_release = scrolled(pointer)
    scroll.release(t)
    assert scroll.coasting
    coast(scroll, t)
    assert not scroll.coasting
    assert scrolled(pointer) < at_release - 300


def test_a_slow_release_or_a_stop_leaves_the_page_there():
    pointer = RecordingPointer()
    scroll = DragScroll(pointer, 1000.0, natural=True)
    scroll.release(drag(scroll, 0.6, 0.5, 1.0))
    assert not scroll.coasting

    scroll = DragScroll(pointer, 4000.0, natural=True)
    scroll.release(drag(scroll, 0.6, 0.4, 0.2))
    assert scroll.coasting
    scroll.stop()
    before = scrolled(pointer)
    coast(scroll, 0.2)
    assert scrolled(pointer) == before


def test_a_still_hand_sends_nothing():
    pointer = RecordingPointer()
    scroll = DragScroll(pointer, 1000.0, natural=True)
    for k in range(60):
        scroll.drag(k * DT, 0.5 + 0.0005 * (-1) ** k)
    assert scrolled(pointer) == 0
