"""Lightweight, allocation-free performance meters."""

from __future__ import annotations

import time
from collections.abc import Callable


class Ema:
    """Exponential moving average. The first sample initialises it, so no warm-up bias."""

    __slots__ = ("_alpha", "_value")

    def __init__(self, alpha: float = 0.1) -> None:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha must be in (0, 1]")
        self._alpha = alpha
        self._value: float | None = None

    def update(self, sample: float) -> float:
        self._value = sample if self._value is None else self._value + self._alpha * (sample - self._value)
        return self._value

    @property
    def value(self) -> float:
        return 0.0 if self._value is None else self._value

    def reset(self) -> None:
        self._value = None


class RateMeter:
    """Events per second (e.g. FPS), smoothed over the interval between consecutive ticks."""

    __slots__ = ("_clock", "_interval", "_last")

    def __init__(self, alpha: float = 0.1, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._interval = Ema(alpha)
        self._last: float | None = None

    def tick(self) -> float:
        now = self._clock()
        if self._last is not None and now > self._last:
            self._interval.update(now - self._last)
        self._last = now
        return self.rate

    @property
    def rate(self) -> float:
        interval = self._interval.value
        return 1.0 / interval if interval > 0 else 0.0

    def reset(self) -> None:
        self._interval.reset()
        self._last = None
