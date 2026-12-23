"""Qt application bootstrap."""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import cast

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine, QQmlError
from PySide6.QtQuick import QQuickWindow

import gestura.ui.items  # noqa: F401 - registers the items painted in Python with QML
from gestura import APP_NAME, __version__
from gestura.core.settings import Settings
from gestura.ui.backend import Backend
from gestura.ui.hotkey import GlobalHotkey
from gestura.ui.overlay import Overlay

log = logging.getLogger(__name__)

UI = Path(__file__).parent


def _log_uncaught(exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
    # Qt swallows exceptions raised in slots; make sure they at least reach the log file.
    log.critical("Uncaught exception", exc_info=(exc_type, exc, tb))


def _log_qml(warnings: list[QQmlError]) -> None:
    for warning in warnings:
        log.warning("QML: %s", warning.toString())


def prepare() -> None:
    """Call it before the first window.

    Some items are painted in Python. With a render thread, that thread waits for Python's lock while the main thread,
    holding it, waits for the render thread to finish the frame: the app freezes. So Qt draws from the main thread.
    """
    os.environ["QSG_RENDER_LOOP"] = "basic"
    if sys.platform == "linux" and os.environ.get("DISPLAY"):
        # Wayland lets no window choose its place or stay on top, which the overlay needs; X11 windows still may, also
        # on a Wayland desktop. An explicit QT_QPA_PLATFORM wins.
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb;wayland")


class Interface:
    """The windows, over a ``Backend``."""

    def __init__(self, settings: Settings, save_settings: Callable[[Settings], None]) -> None:
        self.backend = Backend(settings, save_settings)
        self._engine = QQmlApplicationEngine()
        self._engine.warnings.connect(_log_qml)
        self.window = self._load("Main.qml", app=self.backend)
        self.island = self._load("Island.qml", status=self.backend.doing)
        self.overlay = Overlay(self.backend, self.island, self.window)
        self._hotkey = GlobalHotkey(settings.control.hotkey, self.backend)
        self._hotkey.activated.connect(self.backend.toggle_control)
        self._hotkey.register()

    def _load(self, name: str, **properties: object) -> QQuickWindow:
        before = len(self._engine.rootObjects())
        self._engine.setInitialProperties(properties)
        self._engine.load(QUrl.fromLocalFile(str(UI / "qml" / name)))
        roots = self._engine.rootObjects()
        if len(roots) == before:
            raise RuntimeError(f"{name} did not load; the log has the reason")
        return cast(QQuickWindow, roots[-1])

    def close(self) -> None:
        self._hotkey.unregister()
        self.backend.close()
        self.overlay.close()
        self.window.close()
        del self._engine  # the windows go before the backend they are bound to


def run_gui(settings: Settings, settings_path: Path) -> int:
    sys.excepthook = _log_uncaught
    prepare()
    app = QGuiApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(UI / "assets" / "icon.png")))
    interface = Interface(settings, save_settings=lambda s: s.save(settings_path))
    app.setQuitOnLastWindowClosed(False)  # the overlay's windows don't keep the app alive, nor end it
    interface.window.closing.connect(lambda _: app.quit())
    try:
        return app.exec()
    finally:
        interface.close()
