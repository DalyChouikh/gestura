import numpy as np
import pytest

from gestura.application.engine import MAX_CONSECUTIVE_MISSES, TrackingEngine, to_rgb, zoomed
from gestura.domain.hand import NUM_LANDMARKS, Hand, Handedness
from gestura.domain.ports import FrameSourceError


class FakeSource:
    def __init__(self, frames):
        self.frames = list(frames)
        self.opened = self.closed = False

    def open(self):
        self.opened = True

    def read(self):
        return self.frames.pop(0) if self.frames else None

    def close(self):
        self.closed = True

    @property
    def description(self):
        return "fake"


class FakeTracker:
    def __init__(self):
        self.seen = []
        self.closed = False

    def detect(self, rgb, timestamp_ms):
        self.seen.append((rgb.copy(), timestamp_ms))
        pts = np.zeros((NUM_LANDMARKS, 3), np.float32)
        return (Hand(pts, pts, Handedness.RIGHT, 0.95),)

    def close(self):
        self.closed = True


def _bgr_frame():
    frame = np.zeros((2, 3, 3), np.uint8)
    frame[0, 0] = (255, 0, 0)  # pure blue in BGR, top-left
    return frame


def test_to_rgb_converts_and_mirrors():
    frame = _bgr_frame()
    plain = to_rgb(frame, mirror=False)
    assert tuple(plain[0, 0]) == (0, 0, 255)
    mirrored = to_rgb(frame, mirror=True)
    assert tuple(mirrored[0, -1]) == (0, 0, 255)
    assert mirrored.flags["C_CONTIGUOUS"]


def test_zoomed_keeps_the_middle():
    frame = np.arange(8 * 12 * 3, dtype=np.uint8).reshape(8, 12, 3)
    assert zoomed(frame, 1.0) is frame
    assert (zoomed(frame, 2.0) == frame[2:6, 3:9]).all()


def test_step_runs_tracker_and_lifecycle():
    source, tracker = FakeSource([_bgr_frame(), _bgr_frame()]), FakeTracker()
    clock = iter([100, 133])
    with TrackingEngine(source, tracker, mirror=True, clock_ms=lambda: next(clock)) as engine:
        first = engine.step()
        second = engine.step()
    assert source.opened
    assert source.closed
    assert tracker.closed
    assert [t for _, t in tracker.seen] == [100, 133]
    assert first.tracking.hands[0].handedness is Handedness.RIGHT
    assert second.frame_rgb.shape == (2, 3, 3)
    assert second.inference_ms >= 0


def test_missing_frames_eventually_raise():
    engine = TrackingEngine(FakeSource([]), FakeTracker())
    for _ in range(MAX_CONSECUTIVE_MISSES - 1):
        assert engine.step() is None
    with pytest.raises(FrameSourceError):
        engine.step()


def test_tracker_closed_even_if_source_close_fails():
    class BadSource(FakeSource):
        def close(self):
            raise RuntimeError("boom")

    tracker = FakeTracker()
    engine = TrackingEngine(BadSource([]), tracker)
    with pytest.raises(RuntimeError):
        engine.close()
    assert tracker.closed
