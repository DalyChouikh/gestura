"""MediaPipe Hand Landmarker adapter implementing the ``HandTracker`` port."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

from gestura.core.settings import TrackingSettings
from gestura.domain.hand import Hand, Handedness
from gestura.domain.ports import ImageArray

log = logging.getLogger(__name__)

_SWAP = {Handedness.LEFT: Handedness.RIGHT, Handedness.RIGHT: Handedness.LEFT}


class MediaPipeHandTracker:
    """Runs the landmarker in VIDEO mode: after the first detection it *tracks* the hand from frame to frame
    and only re-runs the palm detector when tracking is lost, which is several times faster than per-image
    detection.

    MediaPipe labels handedness assuming a mirrored (selfie) image. Pass ``mirrored=False`` when frames are not
    flipped so that "Left"/"Right" still describe the user's real hands.
    """

    def __init__(self, model_path: Path, settings: TrackingSettings, *, mirrored: bool = True) -> None:
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=settings.max_hands,
            min_hand_detection_confidence=settings.min_detection_confidence,
            min_hand_presence_confidence=settings.min_presence_confidence,
            min_tracking_confidence=settings.min_tracking_confidence,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._mirrored = mirrored
        self._last_timestamp = -1
        log.info("Hand landmarker ready (max %d hand(s))", settings.max_hands)

    def detect(self, rgb: ImageArray, timestamp_ms: int) -> tuple[Hand, ...]:
        # MediaPipe rejects non-increasing timestamps; guard against clock ties.
        timestamp_ms = max(timestamp_ms, self._last_timestamp + 1)
        self._last_timestamp = timestamp_ms
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        return tuple(
            self._to_hand(points, world, categories)
            for points, world, categories in zip(
                result.hand_landmarks, result.hand_world_landmarks, result.handedness, strict=True
            )
        )

    def close(self) -> None:
        self._landmarker.close()

    def _to_hand(self, points: Sequence[Any], world: Sequence[Any], categories: Sequence[Any]) -> Hand:
        best = categories[0]
        handedness = Handedness(best.category_name)
        if not self._mirrored:
            handedness = _SWAP[handedness]
        return Hand(
            landmarks=_as_array(points),
            world=_as_array(world),
            handedness=handedness,
            score=float(best.score),
        )


def _as_array(points: Sequence[Any]) -> np.ndarray:
    return np.array([(p.x, p.y, p.z) for p in points], dtype=np.float32)
