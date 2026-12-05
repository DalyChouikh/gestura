"""The per-frame tracking loop: frame source -> pre-processing -> hand tracker -> result.

Framework-free: it only talks to the domain ports, so the same engine drives the GUI, the headless benchmark and
the unit tests (with fake sources and trackers).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from types import TracebackType

import numpy as np

from gestura.core.metrics import Ema, RateMeter
from gestura.domain.hand import TrackingResult
from gestura.domain.ports import FrameSource, FrameSourceError, HandTracker, ImageArray

#: Consecutive empty reads tolerated before the source is considered lost (~1 s at 30 fps).
MAX_CONSECUTIVE_MISSES = 30


@dataclass(frozen=True, slots=True, eq=False)
class FrameResult:
    frame_rgb: ImageArray  # what the tracker saw (mirrored if enabled), (H, W, 3) uint8 RGB
    tracking: TrackingResult
    fps: float  # smoothed end-to-end frames per second
    inference_ms: float  # smoothed tracker latency


def to_rgb(frame_bgr: ImageArray, *, mirror: bool) -> ImageArray:
    """BGR -> RGB, optionally mirrored, in a single contiguous copy (no OpenCV needed)."""
    view = frame_bgr[:, ::-1, ::-1] if mirror else frame_bgr[:, :, ::-1]
    return np.ascontiguousarray(view)


class TrackingEngine:
    """Owns a frame source and a tracker. Not thread-safe: create, step and close it from one thread."""

    def __init__(
        self,
        source: FrameSource,
        tracker: HandTracker,
        *,
        mirror: bool = True,
        clock_ms: Callable[[], int] = lambda: time.monotonic_ns() // 1_000_000,
    ) -> None:
        self._source = source
        self._tracker = tracker
        self._mirror = mirror
        self._clock_ms = clock_ms
        self._rate = RateMeter(alpha=0.1)
        self._latency = Ema(alpha=0.1)
        self._misses = 0

    @property
    def source_description(self) -> str:
        return self._source.description

    def start(self) -> None:
        self._source.open()

    def step(self) -> FrameResult | None:
        """Process the next frame. Returns ``None`` when the source had no frame this time.

        Raises ``FrameSourceError`` when the source stays silent for too long (e.g. camera unplugged).
        """
        frame = self._source.read()
        if frame is None:
            self._misses += 1
            if self._misses >= MAX_CONSECUTIVE_MISSES:
                raise FrameSourceError(f"{self._source.description} stopped sending frames")
            return None
        self._misses = 0

        rgb = to_rgb(frame, mirror=self._mirror)
        timestamp = self._clock_ms()
        started = time.perf_counter()
        hands = self._tracker.detect(rgb, timestamp)
        inference_ms = (time.perf_counter() - started) * 1000.0

        return FrameResult(
            frame_rgb=rgb,
            tracking=TrackingResult(timestamp_ms=timestamp, hands=hands, inference_ms=inference_ms),
            fps=self._rate.tick(),
            inference_ms=self._latency.update(inference_ms),
        )

    def close(self) -> None:
        try:
            self._source.close()
        finally:
            self._tracker.close()

    def __enter__(self) -> TrackingEngine:
        self.start()
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()
