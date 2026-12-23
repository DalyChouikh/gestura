"""Runs a Gestura session on a background thread and hands frames to the GUI without ever blocking it."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QImage

from gestura.application.session import Session, SessionFrame
from gestura.bootstrap import build_controller, build_session
from gestura.core.settings import Settings
from gestura.domain.ports import ControlNotAllowedError, FrameSourceError, ImageArray
from gestura.infrastructure.model_store import ModelStoreError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, eq=False)
class FramePacket:
    image: QImage
    frame: SessionFrame


def to_qimage(rgb: ImageArray) -> QImage:
    """Wrap an RGB array and deep-copy it, so the QImage stays valid after the array is reused."""
    height, width, _ = rgb.shape
    return QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888).copy()


class TrackingWorker(QObject):
    """Lives on a ``QThread``. ``stop``, ``frame_consumed`` and the ``set_control…`` methods may be called from any
    thread; ``finished`` is emitted exactly once.

    Back-pressure: a frame is only sent to the GUI after it called ``frame_consumed()``, so if painting is ever
    slower than the camera, frames are dropped for display. The mouse controller still runs on every frame.
    """

    frame_ready = Signal(object)  # FramePacket
    status_changed = Signal(str)
    failed = Signal(str)
    refused = Signal(object)  # ControlNotAllowedError
    finished = Signal()

    def __init__(self, settings: Settings, control_enabled: bool) -> None:
        super().__init__()
        self._settings = settings
        self._control_enabled = control_enabled
        self._session: Session | None = None
        self._stop = threading.Event()
        self._new_control: Settings | None = None
        self._gui_ready = threading.Event()
        self._gui_ready.set()

    def stop(self) -> None:
        self._stop.set()

    def frame_consumed(self) -> None:
        self._gui_ready.set()

    def set_control_enabled(self, enabled: bool) -> None:
        self._control_enabled = enabled
        if (session := self._session) is not None:
            session.set_control_enabled(enabled)

    def set_control(self, settings: Settings) -> None:
        """Use other control settings from the next frame on, without stopping the camera."""
        self._new_control = settings

    @Slot()
    def run(self) -> None:
        try:
            self.status_changed.emit("Getting ready")
            session = build_session(self._settings, progress=self._report_download)
            self._session = session  # publish first, then apply: no lost update from set_control_enabled
            session.set_control_enabled(self._control_enabled)
            self.status_changed.emit("Opening the camera")
            with session:
                log.info("Tracking from %s", session.source_description)
                while not self._stop.is_set():
                    if (new := self._new_control) is not None:
                        self._new_control = None
                        session.replace_control(build_controller(new))
                    frame = session.step()
                    if frame is not None and self._gui_ready.is_set():
                        self._gui_ready.clear()
                        self.frame_ready.emit(FramePacket(to_qimage(frame.frame.frame_rgb), frame))
        except ControlNotAllowedError as exc:
            log.warning("%s", exc)
            self.refused.emit(exc)
        except (FrameSourceError, ModelStoreError) as exc:
            log.error("%s", exc)
            self.failed.emit(str(exc))
        except Exception:
            log.exception("Tracking stopped by an unexpected error")
            self.failed.emit("Something went wrong. The log file has the details.")
        finally:
            self._session = None
            self.finished.emit()

    def _report_download(self, done: int, total: int) -> None:
        if total:
            self.status_changed.emit(f"Downloading the hand model, {100 * done // total}%")
