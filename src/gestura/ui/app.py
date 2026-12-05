"""Qt application bootstrap."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import TracebackType

from PySide6.QtWidgets import QApplication

from gestura import APP_NAME, __version__
from gestura.core.settings import Settings
from gestura.ui.main_window import MainWindow
from gestura.ui.theme import STYLESHEET
from gestura.ui.widgets import app_icon

log = logging.getLogger(__name__)


def _log_uncaught(exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None) -> None:
    # Qt swallows exceptions raised in slots; make sure they at least reach the log file.
    log.critical("Uncaught exception", exc_info=(exc_type, exc, tb))


def run_gui(settings: Settings, settings_path: Path) -> int:
    sys.excepthook = _log_uncaught
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    app.setWindowIcon(app_icon())
    window = MainWindow(settings, save_settings=lambda s: s.save(settings_path))
    window.show()
    return app.exec()
