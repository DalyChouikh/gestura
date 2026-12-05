"""Runs the tracking engine on a background thread and hands frames to the GUI without ever blocking it."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtGui import QImage

from gestura.application.engine import FrameResult
from gestura.bootstrap import build_engine
from gestura.core.settings import Settings
from gestura.domain.ports import FrameSourceError, ImageArray
from gestura.infrastructure.model_store import ModelStoreError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, eq=False)
class FramePacket:
    image: QImage
    result: FrameResult


def to_qimage(rgb: ImageArray) -> QImage:
    """Wrap an RGB array and deep-copy it, so the QImage stays valid after the array is reused."""
    height, width, _ = rgb.shape
    return QImage(rgb.data, width, height, rgb.strides[0], QImage.Format.Format_RGB888).copy()


class TrackingWorker(QObject):
    """Lives on a ``QThread``. Call ``stop()`` from any thread; ``finished`` is emitted exactly once.

    Back-pressure: a new frame is only emitted after the GUI called ``frame_consumed()``, so if painting is ever
    slower than the camera, old frames are dropped instead of queuing up and adding lag.
    """

    frame_ready = Signal(object)  # FramePacket
    status_changed = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self._settings = settings
        self._stop = threading.Event()
        self._gui_ready = threading.Event()
        self._gui_ready.set()

    def stop(self) -> None:
        self._stop.set()

    def frame_consumed(self) -> None:
        self._gui_ready.set()

    @Slot()
    def run(self) -> None:
        try:
            self.status_changed.emit("Loading hand model…")
            engine = build_engine(self._settings, progress=self._report_download)
            self.status_changed.emit("Opening camera…")
            with engine:
                self.status_changed.emit(engine.source_description)
                while not self._stop.is_set():
                    result = engine.step()
                    if result is not None and self._gui_ready.is_set():
                        self._gui_ready.clear()
                        self.frame_ready.emit(FramePacket(to_qimage(result.frame_rgb), result))
        except (FrameSourceError, ModelStoreError) as exc:
            log.error("%s", exc)
            self.failed.emit(str(exc))
        except Exception:
            log.exception("Tracking stopped by an unexpected error")
            self.failed.emit("Unexpected error. Details are in the log file.")
        finally:
            self.finished.emit()

    def _report_download(self, done: int, total: int) -> None:
        if total:
            self.status_changed.emit(f"Downloading hand model… {100 * done // total}%")
