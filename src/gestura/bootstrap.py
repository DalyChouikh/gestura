"""Composition root: the only place that wires concrete adapters to the application layer."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

from gestura.application.engine import TrackingEngine
from gestura.application.gesture_control import GestureController
from gestura.application.gesture_recognition import ModelPoseClassifier, PoseGate, PoseRecognizer, SwipeDetector
from gestura.application.session import Session
from gestura.application.swipes import StrokeSwipeDetector
from gestura.core.paths import models_dir
from gestura.core.session import on_wayland
from gestura.core.settings import Settings
from gestura.domain.ports import HandTracker, KeyOutput, PointerOutput
from gestura.infrastructure.bundled_models import MOTION_MODEL, POSE_MODEL, load_bundled
from gestura.infrastructure.model_store import HAND_LANDMARKER, ProgressCallback, ensure_model


def build_tracker(settings: Settings, progress: ProgressCallback | None = None) -> HandTracker:
    """The hand tracker. Its model comes with the packaged app; from source it is downloaded on first use."""
    from gestura.infrastructure.mediapipe_tracker import MediaPipeHandTracker

    shipped = Path(__file__).parent / "models"
    folder = shipped if (shipped / HAND_LANDMARKER.filename).is_file() else models_dir()
    model_path = ensure_model(HAND_LANDMARKER, folder, progress)
    return MediaPipeHandTracker(model_path, settings.tracking, mirrored=settings.camera.mirror)


def build_engine(settings: Settings, progress: ProgressCallback | None = None) -> TrackingEngine:
    """Create a ready-to-start engine.

    Heavy imports (OpenCV, MediaPipe) happen here, not at module import, so the GUI can appear instantly.
    """
    from gestura.infrastructure.camera import OpenCVCamera

    tracker = build_tracker(settings, progress)
    camera = settings.camera
    if camera.zoom > 1.0:
        camera = replace(camera, width=max(camera.width, 1280), height=max(camera.height, 720))
    return TrackingEngine(OpenCVCamera(camera), tracker, mirror=camera.mirror, zoom=camera.zoom)


def _system_pointer() -> PointerOutput:
    if sys.platform == "win32":
        from gestura.infrastructure.win_input import SendInputPointer

        return SendInputPointer()
    if sys.platform == "darwin":
        from gestura.infrastructure.mac import QuartzPointer

        return QuartzPointer()
    from gestura.infrastructure.x11 import Connection, XTestPointer

    if not on_wayland():
        return XTestPointer()
    from gestura.infrastructure.uinput import UInputPointer

    # Wayland tells nobody where the displays and the cursor are, but its X server for older programs does.
    connection = Connection()
    try:
        return UInputPointer(connection.display_under_cursor())
    finally:
        connection.close()


def build_pointer() -> PointerOutput:
    """The mouse of this system. Raises ``ControlNotAllowedError`` where the user has to permit it first."""
    from gestura.infrastructure.smooth_pointer import SmoothPointer

    return SmoothPointer(_system_pointer())


def build_keys() -> KeyOutput:
    if sys.platform == "win32":
        from gestura.infrastructure.win_input import SendInputKeys

        return SendInputKeys()
    if sys.platform == "darwin":
        from gestura.infrastructure.mac import QuartzKeys

        return QuartzKeys()
    if on_wayland():
        from gestura.infrastructure.uinput import UInputKeys

        return UInputKeys()
    from gestura.infrastructure.x11 import XTestKeys

    return XTestKeys()


def build_controller(
    settings: Settings, pointer: PointerOutput | None = None, keys: KeyOutput | None = None
) -> GestureController:
    """The trained models (shipped in the package) behind the gesture controller, driving this system's mouse and keys
    unless others are given. ``control.swipe_rule`` chooses between the swipe rule that also looks at the movement and
    the first one, the model at 0.95 alone."""
    mirrored = settings.camera.mirror
    poses = PoseRecognizer(load_bundled(POSE_MODEL), mirrored=mirrored)
    motion = load_bundled(MOTION_MODEL)
    rule = StrokeSwipeDetector if settings.control.swipe_rule == "stroke" else SwipeDetector
    swipes = rule(motion, mirrored=mirrored, gate=PoseGate(poses))
    return GestureController(
        settings.control,
        pointer or build_pointer(),
        keys or build_keys(),
        ModelPoseClassifier(poses),
        swipes,
        mirrored=mirrored,
    )


def build_session(settings: Settings, progress: ProgressCallback | None = None) -> Session:
    controller = build_controller(settings)  # first: it says at once if the system doesn't let Gestura move the mouse
    return Session(build_engine(settings, progress), controller)
