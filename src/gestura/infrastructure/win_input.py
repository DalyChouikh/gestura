"""Windows mouse and key output through the ``SendInput`` API (ctypes, no third-party dependency).

Absolute coordinates use the 0..65535 range over the whole virtual desktop (``MOUSEEVENTF_VIRTUALDESK``). This is
independent of display scaling (DPI), so the cursor lands in the same place at 100 %, 150 % or 200 %.
Windows ignores injected input aimed at apps running as administrator when Gestura is not elevated (UIPI).
"""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

from gestura.domain.ports import MouseButton, SystemKey

log = logging.getLogger(__name__)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000
ABSOLUTE_MAX = 65535
#: Tag on every injected event, so Gestura's own input can be told apart from the user's later on.
GESTURA_EXTRA_INFO = 0x47455354  # "GEST"

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
#: Virtual-key codes (winuser.h). They are extended keys.
_KEY_CODES = {
    SystemKey.VOLUME_DOWN: 0xAE,
    SystemKey.VOLUME_UP: 0xAF,
    SystemKey.NEXT_TRACK: 0xB0,
    SystemKey.PREVIOUS_TRACK: 0xB1,
}

_BUTTON_FLAGS = {
    MouseButton.LEFT: (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    MouseButton.RIGHT: (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
}

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    )


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = (("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD))


class _InputUnion(ctypes.Union):
    _fields_ = (("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT))


class INPUT(ctypes.Structure):
    _fields_ = (("type", wintypes.DWORD), ("u", _InputUnion))


def _user32() -> ctypes.WinDLL:
    dll = ctypes.WinDLL("user32", use_last_error=True)
    dll.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    dll.SendInput.restype = wintypes.UINT
    return dll


class SendInputPointer:
    """Implements the ``PointerOutput`` port on Windows."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("SendInputPointer only works on Windows")
        self._user32 = _user32()

    def move_to(self, x: float, y: float) -> None:
        dx = round(min(max(x, 0.0), 1.0) * ABSOLUTE_MAX)
        dy = round(min(max(y, 0.0), 1.0) * ABSOLUTE_MAX)
        self._send(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, dx, dy)

    def press(self, button: MouseButton) -> None:
        self._send(_BUTTON_FLAGS[button][0])

    def release(self, button: MouseButton) -> None:
        self._send(_BUTTON_FLAGS[button][1])

    def scroll(self, units: int) -> None:
        if units:
            self._send(MOUSEEVENTF_WHEEL, data=units & 0xFFFFFFFF)  # a signed amount in an unsigned field

    def _send(self, flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
        event = INPUT(INPUT_MOUSE, _InputUnion(mi=MOUSEINPUT(dx, dy, data, flags, 0, GESTURA_EXTRA_INFO)))
        _send_inputs(self._user32, [event])


class SendInputKeys:
    """Implements the ``KeyOutput`` port on Windows."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("SendInputKeys only works on Windows")
        self._user32 = _user32()

    def tap(self, key: SystemKey) -> None:
        vk = _KEY_CODES[key]
        events = [
            INPUT(INPUT_KEYBOARD, _InputUnion(ki=KEYBDINPUT(vk, 0, flags, 0, GESTURA_EXTRA_INFO)))
            for flags in (KEYEVENTF_EXTENDEDKEY, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP)
        ]
        _send_inputs(self._user32, events)


def _send_inputs(user32: ctypes.WinDLL, events: list[INPUT]) -> None:
    array = (INPUT * len(events))(*events)
    if user32.SendInput(len(events), array, ctypes.sizeof(INPUT)) != len(events):
        # Blocked by UIPI or a secure desktop (lock screen, UAC prompt): not fatal, keep tracking.
        log.debug("SendInput rejected the event (error %d)", ctypes.get_last_error())


class NullPointer:
    """Does nothing: used on non-Windows systems and in tests."""

    def move_to(self, x: float, y: float) -> None:
        pass

    def press(self, button: MouseButton) -> None:
        pass

    def release(self, button: MouseButton) -> None:
        pass

    def scroll(self, units: int) -> None:
        pass


class NullKeys:
    """Does nothing: used on non-Windows systems and in tests."""

    def tap(self, key: SystemKey) -> None:
        pass
