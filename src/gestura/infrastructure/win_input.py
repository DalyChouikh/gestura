"""Windows mouse and key output through the ``SendInput`` API (ctypes, no third-party dependency).

Absolute coordinates use the 0..65535 range over the whole virtual desktop (``MOUSEEVENTF_VIRTUALDESK``). This is
independent of display scaling (DPI), so the cursor lands in the same place at 100 %, 150 % or 200 %.
The hand drives one display, the one the cursor is on when the camera starts. Stretched over two displays side by
side, the same hand movement would send the cursor twice as far across, and twice as shakily.
Windows ignores injected input aimed at apps running as administrator when Gestura is not elevated (UIPI).
"""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes
from dataclasses import dataclass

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
    SystemKey.NEXT_PAGE: 0x22,
    SystemKey.PREVIOUS_PAGE: 0x21,
}

_BUTTON_FLAGS = {
    MouseButton.LEFT: (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    MouseButton.RIGHT: (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
}

ULONG_PTR = ctypes.c_size_t

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
MONITOR_DEFAULTTONEAREST = 2


@dataclass(frozen=True, slots=True)
class Display:
    """A display's place on the virtual desktop, both in pixels."""

    left: int
    top: int
    width: int
    height: int
    desktop: tuple[int, int, int, int]  # left, top, width, height of the whole desktop

    @property
    def aspect(self) -> float:
        return self.width / self.height

    def absolute(self, x: float, y: float) -> tuple[int, int]:
        """(x, y), 0..1 on this display, in the 0..65535 units of the whole desktop. The last pixel is reachable and
        the cursor never leaves the display."""
        left, top, width, height = self.desktop
        px = self.left + round(min(max(x, 0.0), 1.0) * (self.width - 1))
        py = self.top + round(min(max(y, 0.0), 1.0) * (self.height - 1))
        # The middle of the pixel, so whichever way Windows rounds, it is this one.
        return (
            int((px - left + 0.5) * (ABSOLUTE_MAX + 1) / width),
            int((py - top + 0.5) * (ABSOLUTE_MAX + 1) / height),
        )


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


class MONITORINFO(ctypes.Structure):
    _fields_ = (
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    )


def display_under_cursor(user32: ctypes.WinDLL) -> Display:
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    metrics = (SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN)
    left, top, width, height = (user32.GetSystemMetrics(m) for m in metrics)
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    monitor = user32.MonitorFromPoint(point, MONITOR_DEFAULTTONEAREST)
    if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        r = info.rcMonitor
        return Display(r.left, r.top, r.right - r.left, r.bottom - r.top, (left, top, width, height))
    return Display(left, top, max(width, 1), max(height, 1), (left, top, width, height))


def _user32() -> ctypes.WinDLL:
    dll = ctypes.WinDLL("user32", use_last_error=True)
    dll.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
    dll.MonitorFromPoint.argtypes = (wintypes.POINT, wintypes.DWORD)
    dll.MonitorFromPoint.restype = wintypes.HMONITOR
    dll.GetMonitorInfoW.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MONITORINFO))
    dll.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    dll.SendInput.restype = wintypes.UINT
    return dll


class SendInputPointer:
    """Implements the ``PointerOutput`` port on Windows."""

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("SendInputPointer only works on Windows")
        self._user32 = _user32()
        self._display = display_under_cursor(self._user32)
        log.info("Driving the display %s", self._display)

    @property
    def aspect(self) -> float:
        return self._display.aspect

    def move_to(self, x: float, y: float, velocity: tuple[float, float] = (0.0, 0.0)) -> None:
        dx, dy = self._display.absolute(x, y)
        self._send(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, dx, dy)

    def press(self, button: MouseButton) -> None:
        self._send(_BUTTON_FLAGS[button][0])

    def release(self, button: MouseButton) -> None:
        self._send(_BUTTON_FLAGS[button][1])

    def scroll(self, units: int) -> None:
        if units:
            self._send(MOUSEEVENTF_WHEEL, data=units & 0xFFFFFFFF)  # a signed amount in an unsigned field

    def close(self) -> None:
        pass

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

    aspect = 16 / 9

    def move_to(self, x: float, y: float, velocity: tuple[float, float] = (0.0, 0.0)) -> None:
        pass

    def press(self, button: MouseButton) -> None:
        pass

    def release(self, button: MouseButton) -> None:
        pass

    def scroll(self, units: int) -> None:
        pass

    def close(self) -> None:
        pass


class NullKeys:
    """Does nothing: used on non-Windows systems and in tests."""

    def tap(self, key: SystemKey) -> None:
        pass
