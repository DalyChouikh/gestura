"""Webcam adapter (OpenCV) implementing the ``FrameSource`` port."""

from __future__ import annotations

import logging
from types import TracebackType
from typing import cast

import cv2

from gestura.core.settings import CameraBackend, CameraSettings
from gestura.domain.ports import FrameSourceError, ImageArray

log = logging.getLogger(__name__)

_BACKENDS: dict[CameraBackend, int] = {
    CameraBackend.AUTO: cv2.CAP_ANY,
    CameraBackend.DSHOW: cv2.CAP_DSHOW,
    CameraBackend.MSMF: cv2.CAP_MSMF,
}


class CameraError(FrameSourceError):
    """The camera could not be opened or stopped delivering frames."""


class OpenCVCamera:
    """Reads BGR frames from a local camera. Use as a context manager or call ``open``/``close``."""

    def __init__(self, settings: CameraSettings) -> None:
        self._settings = settings
        self._capture: cv2.VideoCapture | None = None
        self._description = f"Camera {settings.index}"

    def open(self) -> None:
        if self._capture is not None:
            return
        s = self._settings
        capture = cv2.VideoCapture(s.index, _BACKENDS[s.backend])
        if not capture.isOpened():
            capture.release()
            raise CameraError(
                f"Camera {s.index} could not be opened. Check that it is connected, "
                "allowed in Windows privacy settings, and not used by another app."
            )
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, s.width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, s.height)
        capture.set(cv2.CAP_PROP_FPS, s.fps)
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # keep only the newest frame -> lower latency
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = capture.get(cv2.CAP_PROP_FPS)
        backend = capture.getBackendName()
        self._description = f"Camera {s.index} · {width}×{height} · {fps:.0f} fps · {backend}"
        self._capture = capture
        log.info("Opened %s", self._description)

    def read(self) -> ImageArray | None:
        if self._capture is None:
            raise CameraError("Camera is not open")
        ok, frame = self._capture.read()
        return cast(ImageArray, frame) if ok else None

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None
            log.info("Closed camera %d", self._settings.index)

    @property
    def description(self) -> str:
        return self._description

    def __enter__(self) -> OpenCVCamera:
        self.open()
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()
