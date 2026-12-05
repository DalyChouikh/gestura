"""Runs the real MediaPipe model (downloaded once into the user's model cache)."""

import numpy as np
import pytest

from gestura.core.paths import models_dir
from gestura.core.settings import TrackingSettings
from gestura.infrastructure.model_store import HAND_LANDMARKER, ModelStoreError, ensure_model

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def tracker():
    from gestura.infrastructure.mediapipe_tracker import MediaPipeHandTracker

    try:
        model = ensure_model(HAND_LANDMARKER, models_dir())
    except ModelStoreError as exc:
        pytest.skip(f"model unavailable: {exc}")
    t = MediaPipeHandTracker(model, TrackingSettings())
    yield t
    t.close()


def test_no_hand_in_blank_image(tracker):
    frame = np.full((480, 640, 3), 127, np.uint8)
    assert tracker.detect(frame, 1) == ()


def test_repeated_timestamps_are_tolerated(tracker):
    frame = np.zeros((240, 320, 3), np.uint8)
    tracker.detect(frame, 10)
    tracker.detect(frame, 10)  # would raise inside MediaPipe without the guard


@pytest.mark.parametrize(
    ("raw", "mirrored", "expected"),
    [("Left", True, "Right"), ("Right", True, "Left"), ("Left", False, "Left"), ("Right", False, "Right")],
)
def test_handedness_follows_the_real_hand(raw, mirrored, expected):
    from gestura.infrastructure.mediapipe_tracker import resolve_handedness

    assert resolve_handedness(raw, mirrored=mirrored) == expected
