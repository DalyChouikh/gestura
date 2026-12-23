"""The question whether Gestura may use the camera, which a Mac wants asked before the camera is opened.

Qt has this too (``QCameraPermission``), but its plugin isn't part of PySide6-Essentials, and without it Qt answers no.
"""

from __future__ import annotations

import sys
from collections.abc import Callable

from PySide6.QtCore import QObject, Signal

DENIED = "Gestura may not use the camera. Switch it on in System Settings, under Privacy & Security, Camera."


class _Question(QObject):
    answered = Signal(bool)  # from the system's thread to this one


def with_camera_access(context: QObject, then: Callable[[bool], None]) -> None:
    """Calls ``then`` with the answer: at once where nobody has to be asked, else when the user has answered."""
    # From source, macOS asks by itself, and names the terminal: Python gives no reason for wanting a camera.
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        then(True)
        return
    from gestura.infrastructure.mac import CameraAccess, ask_for_camera, camera_access

    if (access := camera_access()) is not CameraAccess.NOT_ASKED:
        then(access is CameraAccess.ALLOWED)
        return
    question = _Question(context)
    question.answered.connect(then)
    ask_for_camera(question.answered.emit)
