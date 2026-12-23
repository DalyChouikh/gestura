"""Scrolling by dragging, as on a phone: the page follows the hand, and keeps going for a moment when it is flicked.

``GestureController`` uses it for the V sign in mouse mode and for the pinch in swipe mode.
"""

from __future__ import annotations

import math
from collections import deque

from gestura.domain.filters import OneEuroFilter
from gestura.domain.ports import PointerOutput

NOTCH = 120  # wheel units per notch (Windows)
_MIN_STEP = 10  # wheel units: smaller amounts wait, so a still hand doesn't send a trickle of tiny scrolls
#: A flick's scrolling fades by 63% in this time. Shorter than a phone's (about 0.5 s): a wheel can't be caught by
#: touching the screen, so it shouldn't run far.
_GLIDE_S = 0.35
_FLICK = 900.0  # wheel units per second at the release under which the page just stops
_FASTEST = 9000.0
_STOP = 150.0
_SPEED_WINDOW_S = 0.12


class DragScroll:
    """Not thread-safe: call it from the tracking thread only. Positions are heights in the image (0 top, 1 bottom)."""

    def __init__(self, pointer: PointerOutput, gain: float, *, natural: bool) -> None:
        self._pointer = pointer
        self._gain = gain if natural else -gain  # natural: hand up (y falls) = scroll down (< 0)
        self._filter = OneEuroFilter(1.0, 10.0, d_cutoff=4.0)
        self._y: float | None = None
        self._left = 0.0  # wheel units not sent yet
        self._recent: deque[tuple[float, float]] = deque()  # (time, total units) while dragging
        self._total = 0.0
        self._velocity = 0.0  # units per second, after a flick
        self._t = 0.0

    @property
    def dragging(self) -> bool:
        return self._y is not None

    @property
    def coasting(self) -> bool:
        return self._velocity != 0.0

    def drag(self, now: float, height: float) -> bool:
        """The hand holds the page at ``height``; True when the page moved. The first call only takes hold of it."""
        self._velocity = 0.0
        y = self._filter(height, now)
        before, self._y, self._t = self._y, y, now
        if before is None:
            return False
        units = (y - before) * self._gain
        self._total += units
        self._recent.append((now, self._total))
        while now - self._recent[0][0] > _SPEED_WINDOW_S:
            self._recent.popleft()
        return self._send(units)

    def release(self, now: float) -> None:
        """The hand lets go: a fast page keeps scrolling (call ``coast`` on every frame), a slow one stops."""
        speed = 0.0
        if len(self._recent) >= 3 and now - self._recent[-1][0] < _SPEED_WINDOW_S:
            (t0, u0), (t1, u1) = self._recent[0], self._recent[-1]
            speed = (u1 - u0) / (t1 - t0)
        self._forget()
        if abs(speed) >= _FLICK:
            self._velocity = math.copysign(min(abs(speed), _FASTEST), speed)
            self._t = now

    def coast(self, now: float) -> bool:
        """After a flick: scroll on, slower and slower. True when the page moved."""
        if not self._velocity:
            return False
        fade = math.exp(-(now - self._t) / _GLIDE_S)
        units = self._velocity * _GLIDE_S * (1.0 - fade)
        self._velocity *= fade
        self._t = now
        if abs(self._velocity) < _STOP:
            self._velocity = 0.0
        return self._send(units)

    def stop(self) -> None:
        self._forget()
        self._velocity = 0.0
        self._left = 0.0

    def _forget(self) -> None:
        self._filter.reset()
        self._y = None
        self._recent.clear()
        self._total = 0.0

    def _send(self, units: float) -> bool:
        self._left += units
        whole = int(self._left)
        if abs(whole) < _MIN_STEP:
            return False
        self._pointer.scroll(whole)
        self._left -= whole
        return True
