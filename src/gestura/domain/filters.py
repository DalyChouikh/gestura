"""Signal conditioning for noisy per-frame measurements."""

from __future__ import annotations

import math

Vector = tuple[float, float]


def _alpha(cutoff: float, dt: float) -> float:
    return 1.0 / (1.0 + 1.0 / (2.0 * math.pi * cutoff * dt))


class OneEuroFilter:
    """1€ filter (Casiez, Roussel & Vogel, CHI 2012): an adaptive low-pass filter.

    When the signal is slow it smooths strongly (no jitter while you hold still). When it moves fast, the cut-off
    frequency rises with the speed (little lag while you move).
    ``min_cutoff`` (Hz): smoothing at rest. Lower means steadier.
    ``beta``: how fast the cut-off grows with speed. Higher means less lag.
    """

    __slots__ = ("_beta", "_d_cutoff", "_dx", "_min_cutoff", "_t", "_x")

    def __init__(self, min_cutoff: float = 1.0, beta: float = 0.0, d_cutoff: float = 1.0) -> None:
        if min_cutoff <= 0 or d_cutoff <= 0 or beta < 0:
            raise ValueError("cut-offs must be > 0 and beta >= 0")
        self._min_cutoff, self._beta, self._d_cutoff = min_cutoff, beta, d_cutoff
        self._x: float | None = None
        self._dx = 0.0
        self._t = 0.0

    def __call__(self, x: float, t: float) -> float:
        """Filter sample ``x`` taken at time ``t`` (seconds, increasing)."""
        if self._x is None or t <= self._t:
            if self._x is None:
                self._x, self._t = x, t
            return self._x
        dt = t - self._t
        dx = (x - self._x) / dt
        self._dx += _alpha(self._d_cutoff, dt) * (dx - self._dx)
        cutoff = self._min_cutoff + self._beta * abs(self._dx)
        self._x += _alpha(cutoff, dt) * (x - self._x)
        self._t = t
        return self._x

    def reset(self) -> None:
        self._x, self._dx, self._t = None, 0.0, 0.0


class PointFilter:
    """The 1€ filter for a point: both axes share one cut-off, set by the point's speed, and it reports the velocity.

    Filtering x and y separately smooths them by different amounts on a diagonal, which bends straight movements.
    The speed estimate follows changes quickly (``d_cutoff``), so the cursor doesn't start late, and speeds under
    ``still_speed`` count as rest, so landmark noise doesn't open the filter while the hand holds still.
    Give both coordinates in the same unit (Gestura uses screen heights).
    """

    __slots__ = ("_beta", "_d_cutoff", "_last", "_min_cutoff", "_still", "_t", "_v", "_x")

    def __init__(
        self, min_cutoff: float = 0.8, beta: float = 12.0, *, d_cutoff: float = 4.0, still_speed: float = 0.12
    ) -> None:
        if min_cutoff <= 0 or d_cutoff <= 0 or beta < 0 or still_speed < 0:
            raise ValueError("cut-offs must be > 0, beta and still_speed >= 0")
        self._min_cutoff, self._beta, self._d_cutoff, self._still = min_cutoff, beta, d_cutoff, still_speed
        self._x: Vector | None = None
        self._last: Vector = (0.0, 0.0)
        self._v: Vector = (0.0, 0.0)
        self._t = 0.0

    def __call__(self, point: Vector, t: float) -> tuple[Vector, Vector]:
        """Filter ``point`` measured at ``t`` (seconds, increasing); returns (position, velocity per second)."""
        if self._x is None or t <= self._t:
            if self._x is None:
                self._x = self._last = point
                self._t = t
            return self._x, self._v
        dt = t - self._t
        a = _alpha(self._d_cutoff, dt)
        raw = ((point[0] - self._last[0]) / dt, (point[1] - self._last[1]) / dt)
        self._v = (self._v[0] + a * (raw[0] - self._v[0]), self._v[1] + a * (raw[1] - self._v[1]))
        speed = max(math.hypot(*self._v) - self._still, 0.0)
        b = _alpha(self._min_cutoff + self._beta * speed, dt)
        self._x = (self._x[0] + b * (point[0] - self._x[0]), self._x[1] + b * (point[1] - self._x[1]))
        self._last, self._t = point, t
        return self._x, self._v

    def reset(self) -> None:
        self._x = None
        self._v = (0.0, 0.0)


class Glide:
    """Turns positions that arrive 30 times a second into movement for a display that redraws 60-240 times a second.

    A camera frame every 33 ms makes the cursor stand still, then jump. Between frames, ``at`` moves it along a
    critically damped spring (no overshoot) towards where the hand is heading: the last position carried on at its
    velocity. That prediction fades out as the hand slows down, so a stop stays a stop, and ends ``HORIZON_S`` after
    the last frame, so a late frame never sends the cursor away.
    """

    HORIZON_S = 0.05
    STIFFNESS = 100.0  # rad/s: the cursor covers 90% of a jump in about 40 ms
    PREDICT_FROM = 0.35  # speed (units/s) at which half of the prediction applies
    _STEP_S = 1 / 240

    __slots__ = ("_aim_at", "_pos", "_speed", "_t", "_target", "_velocity")

    def __init__(self) -> None:
        self._pos: Vector | None = None
        self._speed: Vector = (0.0, 0.0)
        self._target: Vector = (0.0, 0.0)
        self._velocity: Vector = (0.0, 0.0)
        self._aim_at = 0.0
        self._t = 0.0

    def aim(self, t: float, target: Vector, velocity: Vector = (0.0, 0.0)) -> None:
        """A new camera frame: go to ``target``, which is moving at ``velocity``."""
        if self._pos is None:
            self.jump(t, target)
            return
        v = math.hypot(*velocity)
        share = v * v / (v * v + self.PREDICT_FROM**2)
        self._target, self._velocity = target, (velocity[0] * share, velocity[1] * share)
        self._aim_at = t

    def jump(self, t: float, target: Vector) -> None:
        """Be at ``target`` now, at rest."""
        self._pos = self._target = target
        self._speed = self._velocity = (0.0, 0.0)
        self._aim_at = self._t = t

    def at(self, t: float) -> Vector | None:
        """Where the cursor is at ``t`` (seconds, not decreasing), or None before the first ``aim``."""
        if self._pos is None:
            return None
        remaining = min(t - self._t, 0.25)  # after a pause of the whole process, don't simulate it all
        w = self.STIFFNESS
        while remaining > 1e-9:
            h = min(remaining, self._STEP_S)
            remaining -= h
            ahead = min(max(t - remaining - self._aim_at, 0.0), self.HORIZON_S)
            tx, ty = self._target[0] + self._velocity[0] * ahead, self._target[1] + self._velocity[1] * ahead
            (px, py), (sx, sy) = self._pos, self._speed
            sx += (w * w * (tx - px) - 2 * w * sx) * h
            sy += (w * w * (ty - py) - 2 * w * sy) * h
            self._pos, self._speed = (px + sx * h, py + sy * h), (sx, sy)
        self._t = max(self._t, t)
        return self._pos

    @property
    def settled(self) -> bool:
        """The cursor has arrived and isn't expected to move until the next ``aim``."""
        if self._pos is None:
            return True
        carried = math.hypot(*self._velocity) > 1e-3 and self._t - self._aim_at <= self.HORIZON_S
        return not carried and math.dist(self._pos, self._target) < 1e-4 and math.hypot(*self._speed) < 1e-3


class Hysteresis:
    """Boolean switch with two thresholds, so a value hovering near one threshold doesn't flicker on and off.

    ``on_below``: becomes active when the value drops under this; ``off_above``: inactive again above this.
    """

    __slots__ = ("_active", "_off", "_on")

    def __init__(self, on_below: float, off_above: float) -> None:
        if on_below >= off_above:
            raise ValueError("on_below must be smaller than off_above")
        self._on, self._off = on_below, off_above
        self._active = False

    def update(self, value: float) -> bool:
        if self._active and value > self._off:
            self._active = False
        elif not self._active and value < self._on:
            self._active = True
        return self._active

    @property
    def active(self) -> bool:
        return self._active

    def reset(self) -> None:
        self._active = False
