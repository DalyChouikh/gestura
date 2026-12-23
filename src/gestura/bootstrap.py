"""Composition root: the only place that wires concrete adapters to the application layer."""

from __future__ import annotations

import sys
from dataclasses import replace

from gestura.application.engine import TrackingEngine
from gestura.application.gesture_control import GestureController
from gestura.application.gesture_recognition import ModelPoseClassifier, PoseGate, PoseRecognizer, SwipeDetector
from gestura.application.session import Session
from gestura.core.paths import models_dir
from gestura.core.settings import Settings
from gestura.domain.ports import KeyOutput, PointerOutput
from gestura.infrastructure.bundled_models import MOTION_MODEL, POSE_MODEL, load_bundled
from gestura.infrastructure.model_store import HAND_LANDMARKER, ProgressCallback, ensure_model


def build_engine(settings: Settings, progress: ProgressCallback | None = None) -> TrackingEngine:
    """Create a ready-to-start engine. Downloads the hand model on first use.

    Heavy imports (OpenCV, MediaPipe) happen here, not at module import, so the GUI can appear instantly.
    """
    from gestura.infrastructure.camera import OpenCVCamera
    from gestura.infrastructure.mediapipe_tracker import MediaPipeHandTracker

    model_path = ensure_model(HAND_LANDMARKER, models_dir(), progress)
    camera = settings.camera
    if camera.zoom > 1.0:
        camera = replace(camera, width=max(camera.width, 1280), height=max(camera.height, 720))
    tracker = MediaPipeHandTracker(model_path, settings.tracking, mirrored=camera.mirror)
    return TrackingEngine(OpenCVCamera(camera), tracker, mirror=camera.mirror, zoom=camera.zoom)


def build_pointer() -> PointerOutput:
    from gestura.infrastructure.smooth_pointer import SmoothPointer
    from gestura.infrastructure.win_input import NullPointer, SendInputPointer

    return SmoothPointer(SendInputPointer()) if sys.platform == "win32" else NullPointer()


def build_keys() -> KeyOutput:
    from gestura.infrastructure.win_input import NullKeys, SendInputKeys

    return SendInputKeys() if sys.platform == "win32" else NullKeys()


def build_controller(settings: Settings) -> GestureController:
    """The trained models (shipped in the package) behind the gesture controller. The swipe rule is the one measured
    on the test recordings: threshold 0.95, cooldown 800 ms, opposite 2 s, a swipe pose held first, no settle."""
    mirrored = settings.camera.mirror
    pose_model = load_bundled(POSE_MODEL)
    swipes = SwipeDetector(
        load_bundled(MOTION_MODEL), mirrored=mirrored, gate=PoseGate(PoseRecognizer(pose_model, mirrored=mirrored))
    )
    classifier = ModelPoseClassifier(PoseRecognizer(pose_model, mirrored=mirrored))
    return GestureController(settings.control, build_pointer(), build_keys(), classifier, swipes, mirrored=mirrored)


def build_session(settings: Settings, progress: ProgressCallback | None = None) -> Session:
    return Session(build_engine(settings, progress), build_controller(settings))
