"""System-wide keyboard shortcut (Windows ``RegisterHotKey``), delivered as a Qt signal on the GUI thread."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any, override

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

log = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
_MODIFIERS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT, "win": MOD_WIN}
_FUNCTION_KEYS = {f"f{n}": 0x70 + n - 1 for n in range(1, 13)}  # VK_F1..VK_F12


@dataclass(frozen=True, slots=True)
class KeyCombo:
    modifiers: int
    virtual_key: int


def parse_hotkey(text: str) -> KeyCombo:
    """Parse e.g. ``"Ctrl+Alt+G"`` or ``"Ctrl+Shift+F9"``. At least one modifier is required."""
    *mods, key = (part.strip().lower() for part in text.split("+"))
    if not mods or any(m not in _MODIFIERS for m in mods):
        raise ValueError(f"Hotkey {text!r}: use modifiers Ctrl/Alt/Shift/Win followed by one key")
    modifiers = 0
    for m in mods:
        modifiers |= _MODIFIERS[m]
    if len(key) == 1 and key.isalnum():
        vk = ord(key.upper())  # VK codes for A-Z and 0-9 equal their ASCII codes
    elif key in _FUNCTION_KEYS:
        vk = _FUNCTION_KEYS[key]
    else:
        raise ValueError(f"Hotkey {text!r}: unsupported key {key!r} (use A-Z, 0-9 or F1-F12)")
    return KeyCombo(modifiers, vk)


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, hotkey_id: int, callback: Any) -> None:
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


class GlobalHotkey(QObject):
    """Emits ``activated`` whenever the combination is pressed, whichever app has the focus."""

    activated = Signal()
    _next_id = 0xB000  # application-defined ids must be in 0x0000-0xBFFF

    def __init__(self, text: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.text = text
        GlobalHotkey._next_id += 1
        self._id = GlobalHotkey._next_id
        self._filter = _HotkeyFilter(self._id, self.activated.emit)
        self._registered = False

    def register(self) -> bool:
        """Returns False (and logs why) if the hotkey can't be used, e.g. another app already owns it."""
        if sys.platform != "win32":
            return False
        try:
            combo = parse_hotkey(self.text)
        except ValueError as exc:
            log.error("%s", exc)
            return False
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        if not user32.RegisterHotKey(None, self._id, combo.modifiers | MOD_NOREPEAT, combo.virtual_key):
            log.warning(
                "Hotkey %s unavailable (error %d): already used by another app?", self.text, ctypes.get_last_error()
            )
            return False
        app = QCoreApplication.instance()
        if app is not None:
            app.installNativeEventFilter(self._filter)
        self._registered = True
        log.info("Global hotkey %s registered", self.text)
        return True

    def unregister(self) -> None:
        if not self._registered:
            return
        ctypes.WinDLL("user32").UnregisterHotKey(None, self._id)
        app = QCoreApplication.instance()
        if app is not None:
            app.removeNativeEventFilter(self._filter)
        self._registered = False
