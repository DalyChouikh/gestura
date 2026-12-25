"""Headless measurement of the tracking loop on the real camera (no GUI): used for tuning and for the report."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass

import numpy as np

from yeddin.application.engine import TrackingEngine


@dataclass(frozen=True, slots=True)
class BenchmarkReport:
    source: str
    seconds: float
    frames: int
    fps: float
    inference_ms_median: float
    inference_ms_p95: float
    frames_with_hand_pct: float

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def run_benchmark(engine: TrackingEngine, seconds: float, warmup_frames: int = 15) -> BenchmarkReport:
    """Run ``engine`` for ``seconds`` after a short warm-up and summarise throughput and latency."""
    latencies: list[float] = []
    with_hand = frames = 0
    with engine:
        for _ in range(warmup_frames):  # first frames include camera auto-exposure and model initialisation
            engine.step()
        start = time.perf_counter()
        while (elapsed := time.perf_counter() - start) < seconds:
            result = engine.step()
            if result is None:
                continue
            frames += 1
            if result.tracking.inference_ms > 0:  # without a hand, the engine doesn't search every picture
                latencies.append(result.tracking.inference_ms)
            with_hand += bool(result.tracking.hands)
        source = engine.source_description
    lat = np.asarray(latencies or [0.0])
    return BenchmarkReport(
        source=source,
        seconds=round(elapsed, 2),
        frames=frames,
        fps=round(frames / elapsed, 1) if elapsed else 0.0,
        inference_ms_median=round(float(np.median(lat)), 1),
        inference_ms_p95=round(float(np.percentile(lat, 95)), 1),
        frames_with_hand_pct=round(100.0 * with_hand / frames, 1) if frames else 0.0,
    )
