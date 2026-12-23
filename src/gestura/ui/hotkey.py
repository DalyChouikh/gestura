"""System-wide keyboard shortcut, delivered as a Qt signal on the GUI thread."""

from __future__ import annotations

import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, override

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

from gestura.core.session import on_wayland

log = logging.getLogger(__name__)

_NAMES = {"control": "ctrl"}
_MODIFIERS = {"ctrl", "alt", "shift", "win"}
_FUNCTION_KEYS = {f"F{n}" for n in range(1, 13)}


@dataclass(frozen=True, slots=True)
class KeyCombo:
    modifiers: frozenset[str]  # of _MODIFIERS; "win" is Command on a Mac
    key: str  # A-Z, 0-9 or F1-F12


def parse_hotkey(text: str) -> KeyCombo:
    """Parse e.g. ``"Ctrl+Alt+G"`` or ``"Ctrl+Shift+F9"``. At least one modifier is required."""
    *mods, key = (part.strip() for part in text.split("+"))
    modifiers = frozenset(_NAMES.get(m.lower(), m.lower()) for m in mods)
    if not modifiers or not modifiers <= _MODIFIERS:
        raise ValueError(f"Hotkey {text!r}: use modifiers Ctrl/Alt/Shift/Win followed by one key")
    key = key.upper()
    if not (len(key) == 1 and key.isascii() and key.isalnum()) and key not in _FUNCTION_KEYS:
        raise ValueError(f"Hotkey {text!r}: unsupported key {key!r} (use A-Z, 0-9 or F1-F12)")
    return KeyCombo(modifiers, key)


class _Grab(Protocol):
    """The system's side: ``start`` is False when the keys can't be had."""

    def start(self) -> bool: ...

    def stop(self) -> None: ...


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    WM_HOTKEY = 0x0312
    MOD_NOREPEAT = 0x4000
    _FLAGS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}

    class _HotkeyFilter(QAbstractNativeEventFilter):
        def __init__(self, hotkey_id: int, callback: Callable[[], None]) -> None:
            super().__init__()
            self._id, self._callback = hotkey_id, callback

        @override
        def nativeEventFilter(self, eventType: Any, message: Any) -> tuple[bool, int]:
            if eventType == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == self._id:
                    self._callback()
                    return True, 0
            return False, 0

    class WindowsHotkey:
        _next_id = 0xB000  # application-defined ids must be in 0x0000-0xBFFF

        def __init__(self, combo: KeyCombo, callback: Callable[[], None]) -> None:
            WindowsHotkey._next_id += 1
            self._id = WindowsHotkey._next_id
            self._filter = _HotkeyFilter(self._id, callback)
            self._modifiers = sum(_FLAGS[m] for m in combo.modifiers) | MOD_NOREPEAT
            # Key codes: A-Z and 0-9 equal their ASCII codes, VK_F1 is 0x70.
            self._key = 0x70 + int(combo.key[1:]) - 1 if len(combo.key) > 1 else ord(combo.key)

        def start(self) -> bool:
            if not ctypes.WinDLL("user32", use_last_error=True).RegisterHotKey(
                None, self._id, self._modifiers, self._key
            ):
                log.debug("RegisterHotKey failed with %d", ctypes.get_last_error())
                return False
            if (app := QCoreApplication.instance()) is not None:
                app.installNativeEventFilter(self._filter)
            return True

        def stop(self) -> None:
            ctypes.WinDLL("user32").UnregisterHotKey(None, self._id)
            if (app := QCoreApplication.instance()) is not None:
                app.removeNativeEventFilter(self._filter)


def _grab(combo: KeyCombo, callback: Callable[[], None]) -> _Grab | None:
    if sys.platform == "win32":
        return WindowsHotkey(combo, callback)
    if sys.platform == "darwin":
        from gestura.infrastructure.mac import MacHotkey

        return MacHotkey(combo.modifiers, combo.key, callback)
    # On Wayland a program only hears the keys meant for it.
    if sys.platform == "linux" and os.environ.get("DISPLAY") and not on_wayland():
        from gestura.infrastructure.x11 import XHotkey

        return XHotkey(combo.modifiers, combo.key, callback)
    return None


class GlobalHotkey(QObject):
    """Emits ``activated`` whenever the combination is pressed, whichever app has the focus."""

    activated = Signal()

    def __init__(self, text: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.text = text
        self._held: _Grab | None = None

    def register(self) -> bool:
        """Returns False (and logs why) if the hotkey can't be used, e.g. another app already owns it."""
        try:
            grab = _grab(parse_hotkey(self.text), self.activated.emit)
        except ValueError as exc:
            log.error("%s", exc)
            return False
        if grab is None:
            log.info("This desktop has no global shortcuts for apps")
            return False
        if not grab.start():
            log.warning("Hotkey %s unavailable: already used by another app?", self.text)
            return False
        self._held = grab
        log.info("Global hotkey %s registered", self.text)
        return True

    def unregister(self) -> None:
        if self._held is not None:
            self._held.stop()
            self._held = None
