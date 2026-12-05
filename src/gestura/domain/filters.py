"""Signal conditioning for noisy per-frame measurements."""

from __future__ import annotations

import math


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

    @staticmethod
    def _alpha(cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def __call__(self, x: float, t: float) -> float:
        """Filter sample ``x`` taken at time ``t`` (seconds, increasing)."""
        if self._x is None or t <= self._t:
            if self._x is None:
                self._x, self._t = x, t
            return self._x
        dt = t - self._t
        dx = (x - self._x) / dt
        self._dx += self._alpha(self._d_cutoff, dt) * (dx - self._dx)
        cutoff = self._min_cutoff + self._beta * abs(self._dx)
        self._x += self._alpha(cutoff, dt) * (x - self._x)
        self._t = t
        return self._x

    def reset(self) -> None:
        self._x, self._dx, self._t = None, 0.0, 0.0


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
