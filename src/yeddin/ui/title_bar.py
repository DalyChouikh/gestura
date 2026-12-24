"""The window's title and buttons on Windows.

The camera's picture reaches under the title bar, so Qt draws the title and the buttons itself, in a small window over
ours. It hands Windows that picture without its transparency multiplied in, which makes every soft edge solid: the
letters come out fat and jagged on any screen (seen from Qt 6.10 to 6.12). So that small window is hidden and
``qml/TitleBar.qml`` draws both. What a click there does is still up to Qt, which looks only at the place.
"""

from __future__ import annotations

import ctypes
import logging
import sys
from typing import Any

from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickWindow

log = logging.getLogger(__name__)

_CAPTION, _FRAME, _PADDING = 4, 32, 92  # SM_CYCAPTION, SM_CXSIZEFRAME, SM_CXPADDEDBORDER


class TitleBar(QObject):
    """Tells ``window`` how high its own title bar is: ``titleHeight``, which stays 0 where the system draws it."""

    def __init__(self, window: QQuickWindow) -> None:
        super().__init__(window)
        self._window = window
        self._user32: Any = None
        if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
            return
        self._user32 = ctypes.WinDLL("user32")
        self._user32.FindWindowExW.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p)
        self._user32.FindWindowExW.restype = ctypes.c_void_p
        self._user32.GetClassNameW.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int)
        self._user32.ShowWindow.argtypes = (ctypes.c_void_p, ctypes.c_int)
        self._user32.GetDpiForWindow.argtypes = (ctypes.c_void_p,)
        for signal in (window.visibleChanged, window.windowStateChanged, window.screenChanged, window.widthChanged):
            signal.connect(self._refresh)
        self._refresh()

    @Slot()
    def _refresh(self, *_: object) -> None:
        if not self._window.isVisible():
            return
        drawn_by_qt = self._find()
        if drawn_by_qt is None:  # another version of Qt: better its title bar than two
            log.warning("Qt's title bar isn't where it was")
            self._window.setProperty("titleHeight", 0.0)
            return
        self._user32.ShowWindow(drawn_by_qt, 0)
        dpi = self._user32.GetDpiForWindow(int(self._window.winId()))
        height = sum(self._user32.GetSystemMetricsForDpi(part, dpi) for part in (_CAPTION, _FRAME, _PADDING))
        self._window.setProperty("titleHeight", height / self._window.devicePixelRatio())

    def _find(self) -> int | None:
        name = ctypes.create_unicode_buffer(80)
        child = None
        while child := self._user32.FindWindowExW(int(self._window.winId()), child, None, None):
            self._user32.GetClassNameW(child, name, len(name))
            if "titlebar" in name.value:
                return int(child)
        return None
