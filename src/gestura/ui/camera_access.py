"""The question whether Gestura may use the camera, which a Mac wants asked from the main thread before it is opened."""

from __future__ import annotations

import sys
from collections.abc import Callable

from PySide6.QtCore import QCameraPermission, QCoreApplication, QObject, Qt

DENIED = "Gestura may not use the camera. Switch it on in System Settings, under Privacy & Security, Camera."


def with_camera_access(context: QObject, then: Callable[[bool], None]) -> None:
    """Calls ``then`` with the answer: at once where nobody has to be asked, else when the user has answered."""
    app = QCoreApplication.instance()
    # From source, the question is the terminal's to ask: Python itself names no reason for it.
    if sys.platform != "darwin" or not getattr(sys, "frozen", False) or app is None:
        then(True)
        return
    permission = QCameraPermission()
    status = app.checkPermission(permission)
    if status is not Qt.PermissionStatus.Undetermined:
        then(status is Qt.PermissionStatus.Granted)
        return
    app.requestPermission(permission, context, lambda answer: then(answer.status() is Qt.PermissionStatus.Granted))
