"""Composition root: the only place that wires concrete adapters to the application layer."""

from __future__ import annotations

from gestura.application.engine import TrackingEngine
from gestura.core.paths import models_dir
from gestura.core.settings import Settings
from gestura.infrastructure.model_store import HAND_LANDMARKER, ProgressCallback, ensure_model


def build_engine(settings: Settings, progress: ProgressCallback | None = None) -> TrackingEngine:
    """Create a ready-to-start engine. Downloads the hand model on first use.

    Heavy imports (OpenCV, MediaPipe) happen here, not at module import, so the GUI can appear instantly.
    """
    from gestura.infrastructure.camera import OpenCVCamera
    from gestura.infrastructure.mediapipe_tracker import MediaPipeHandTracker

    model_path = ensure_model(HAND_LANDMARKER, models_dir(), progress)
    mirror = settings.camera.mirror
    tracker = MediaPipeHandTracker(model_path, settings.tracking, mirrored=mirror)
    return TrackingEngine(OpenCVCamera(settings.camera), tracker, mirror=mirror)
