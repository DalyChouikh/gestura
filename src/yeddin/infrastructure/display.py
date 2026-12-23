"""Where the display that the hand drives lies on the desktop.

The hand drives one display, the one the cursor is on when the camera starts. Stretched over two displays side by
side, the same hand movement would send the cursor twice as far across, and twice as shakily.
"""

from __future__ import annotations

from dataclasses import dataclass

ABSOLUTE_MAX = 65535


@dataclass(frozen=True, slots=True)
class Display:
    """A display's place on the virtual desktop, both in pixels (in points on a Mac)."""

    left: int
    top: int
    width: int
    height: int
    desktop: tuple[int, int, int, int]  # left, top, width, height of the whole desktop

    @property
    def aspect(self) -> float:
        return self.width / self.height

    def point(self, x: float, y: float) -> tuple[float, float]:
        """(x, y), 0..1 on this display, on the desktop. The last pixel is reachable and the cursor never leaves the
        display."""
        return (
            self.left + min(max(x, 0.0), 1.0) * (self.width - 1),
            self.top + min(max(y, 0.0), 1.0) * (self.height - 1),
        )

    def pixel(self, x: float, y: float) -> tuple[int, int]:
        px, py = self.point(x, y)
        return round(px), round(py)

    def absolute(self, x: float, y: float) -> tuple[int, int]:
        """The same in the 0..65535 units over the whole desktop that Windows and Linux's virtual mouse take."""
        left, top, width, height = self.desktop
        px, py = self.pixel(x, y)
        # The middle of the pixel, so whichever way the system rounds, it is this one.
        return (
            int((px - left + 0.5) * (ABSOLUTE_MAX + 1) / width),
            int((py - top + 0.5) * (ABSOLUTE_MAX + 1) / height),
        )


def around(displays: list[tuple[int, int, int, int]], cursor: tuple[float, float]) -> Display:
    """The display under ``cursor``, else the first one, among (left, top, width, height) of all of them."""
    left, top = min(d[0] for d in displays), min(d[1] for d in displays)
    right, bottom = max(d[0] + d[2] for d in displays), max(d[1] + d[3] for d in displays)
    x, y = cursor
    under = [d for d in displays if d[0] <= x < d[0] + d[2] and d[1] <= y < d[1] + d[3]]
    return Display(*(under or displays)[0], (left, top, right - left, bottom - top))
