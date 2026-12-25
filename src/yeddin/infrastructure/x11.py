"""Mouse, keys and the global shortcut on an X11 desktop, through Xlib and its XTEST extension (ctypes, no third-party
dependency).

XTEST events look to every program like those of a real mouse. The wheel only turns by whole notches here: a notch is
a press of button 4 or 5.
"""

from __future__ import annotations

import sys

if sys.platform != "linux":
    raise ImportError("X11 is only used on Linux")

import ctypes
import logging
import os
import select
import threading
from collections.abc import Callable
from ctypes import CFUNCTYPE, POINTER, byref, c_char_p, c_int, c_uint, c_ulong, c_void_p
from typing import Any

from yeddin.domain.ports import MouseButton, SystemKey
from yeddin.infrastructure.display import Display, around

log = logging.getLogger(__name__)

NOTCH = 120  # wheel units
_BUTTONS = {MouseButton.LEFT: 1, MouseButton.RIGHT: 3}
_WHEEL_UP, _WHEEL_DOWN = 4, 5
#: Keysyms (X11/keysymdef.h, X11/XF86keysym.h).
_KEYSYMS = {
    SystemKey.VOLUME_DOWN: 0x1008FF11,
    SystemKey.VOLUME_UP: 0x1008FF13,
    SystemKey.MUTE: 0x1008FF12,
    SystemKey.PLAY_PAUSE: 0x1008FF14,
    SystemKey.PREVIOUS_TRACK: 0x1008FF16,
    SystemKey.NEXT_TRACK: 0x1008FF17,
    SystemKey.PREVIOUS_PAGE: 0xFF55,
    SystemKey.NEXT_PAGE: 0xFF56,
}
_MODIFIERS = {"shift": 1 << 0, "ctrl": 1 << 2, "alt": 1 << 3, "win": 1 << 6}
_CAPS_LOCK, _NUM_LOCK = 1 << 1, 1 << 4
_KEY_PRESS = 2


class _MonitorInfo(ctypes.Structure):
    """XRRMonitorInfo."""

    _fields_ = (
        ("name", c_ulong),
        ("primary", c_int),
        ("automatic", c_int),
        ("noutput", c_int),
        ("x", c_int),
        ("y", c_int),
        ("width", c_int),
        ("height", c_int),
        ("mwidth", c_int),
        ("mheight", c_int),
        ("outputs", c_void_p),
    )


class _ErrorEvent(ctypes.Structure):
    """XErrorEvent."""

    _fields_ = (
        ("type", c_int),
        ("display", c_void_p),
        ("resourceid", c_ulong),
        ("serial", c_ulong),
        ("error_code", ctypes.c_ubyte),
        ("request_code", ctypes.c_ubyte),
        ("minor_code", ctypes.c_ubyte),
    )


_ErrorHandler = CFUNCTYPE(c_int, c_void_p, POINTER(_ErrorEvent))


def _libraries() -> tuple[ctypes.CDLL, ctypes.CDLL, ctypes.CDLL]:
    x, test, randr = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6"), ctypes.CDLL("libXrandr.so.2")
    x.XOpenDisplay.argtypes, x.XOpenDisplay.restype = (c_char_p,), c_void_p
    x.XDefaultRootWindow.argtypes, x.XDefaultRootWindow.restype = (c_void_p,), c_ulong
    x.XKeysymToKeycode.argtypes, x.XKeysymToKeycode.restype = (c_void_p, c_ulong), ctypes.c_ubyte
    x.XQueryPointer.argtypes = (
        c_void_p, c_ulong, POINTER(c_ulong), POINTER(c_ulong), POINTER(c_int), POINTER(c_int), POINTER(c_int),
        POINTER(c_int), POINTER(c_uint),
    )  # fmt: skip
    x.XGrabKey.argtypes = (c_void_p, c_int, c_uint, c_ulong, c_int, c_int, c_int)
    x.XNextEvent.argtypes = (c_void_p, c_void_p)
    x.XSetErrorHandler.argtypes, x.XSetErrorHandler.restype = (c_void_p,), c_void_p
    x.XSync.argtypes = (c_void_p, c_int)
    for name in ("XFlush", "XCloseDisplay", "XConnectionNumber", "XPending"):
        getattr(x, name).argtypes = (c_void_p,)
    test.XTestQueryExtension.argtypes = (c_void_p, *(POINTER(c_int),) * 4)
    test.XTestFakeMotionEvent.argtypes = (c_void_p, c_int, c_int, c_int, c_ulong)
    test.XTestFakeButtonEvent.argtypes = (c_void_p, c_uint, c_int, c_ulong)
    test.XTestFakeKeyEvent.argtypes = (c_void_p, c_uint, c_int, c_ulong)
    randr.XRRGetMonitors.argtypes = (c_void_p, c_ulong, c_int, POINTER(c_int))
    randr.XRRGetMonitors.restype = POINTER(_MonitorInfo)
    randr.XRRFreeMonitors.argtypes = (POINTER(_MonitorInfo),)
    x.XInitThreads()
    return x, test, randr


class Connection:
    """One connection to the X server. Use each from one thread at a time."""

    def __init__(self) -> None:
        self.x, self.test, self._randr = _libraries()
        self.display: Any = self.x.XOpenDisplay(None)
        if not self.display:
            raise OSError(f"No X server at DISPLAY={os.environ.get('DISPLAY', '')!r}")
        self.root = self.x.XDefaultRootWindow(self.display)

    def can_fake_input(self) -> bool:
        return bool(self.test.XTestQueryExtension(self.display, *(byref(c_int()) for _ in range(4))))

    def cursor(self) -> tuple[int, int]:
        x, y = c_int(), c_int()
        others = (byref(c_ulong()), byref(c_ulong()))
        self.x.XQueryPointer(
            self.display, self.root, *others, byref(x), byref(y), byref(c_int()), byref(c_int()), byref(c_uint())
        )
        return x.value, y.value

    def display_under_cursor(self) -> Display:
        count = c_int()
        monitors = self._randr.XRRGetMonitors(self.display, self.root, 1, byref(count))
        found = [(m.x, m.y, m.width, m.height) for m in monitors[: count.value]] if monitors else []
        if monitors:
            self._randr.XRRFreeMonitors(monitors)
        if not found:
            raise OSError("The X server names no display")
        return around(found, self.cursor())

    def keycode(self, keysym: int) -> int:
        return int(self.x.XKeysymToKeycode(self.display, keysym))

    def flush(self) -> None:
        self.x.XFlush(self.display)

    def close(self) -> None:
        if self.display:
            self.x.XCloseDisplay(self.display)
            self.display = None


class Wheel:
    """Turns wheel units into whole notches, keeping the rest for the next time."""

    def __init__(self) -> None:
        self._rest = 0

    def notches(self, units: int) -> int:
        if units * self._rest < 0:
            self._rest = 0  # the other way: what was left of this way doesn't count against it
        self._rest += units
        whole = int(self._rest / NOTCH)
        self._rest -= whole * NOTCH
        return whole


class XTestPointer:
    """Implements the ``PointerOutput`` port on X11."""

    def __init__(self) -> None:
        self._c = Connection()
        if not self._c.can_fake_input():
            raise OSError("The X server has no XTEST extension")
        self._display = self._c.display_under_cursor()
        self._wheel = Wheel()
        log.info("Driving the display %s", self._display)

    @property
    def aspect(self) -> float:
        return self._display.aspect

    def move_to(self, x: float, y: float, velocity: tuple[float, float] = (0.0, 0.0)) -> None:
        if self._c.display:
            self._c.test.XTestFakeMotionEvent(self._c.display, -1, *self._display.pixel(x, y), 0)
            self._c.flush()

    def press(self, button: MouseButton) -> None:
        self._button(_BUTTONS[button], True)

    def release(self, button: MouseButton) -> None:
        self._button(_BUTTONS[button], False)

    def scroll(self, units: int) -> None:
        notches = self._wheel.notches(units)
        for _ in range(abs(notches)):
            for down in (True, False):
                self._button(_WHEEL_UP if notches > 0 else _WHEEL_DOWN, down)

    def close(self) -> None:
        self._c.close()

    def _button(self, button: int, down: bool) -> None:
        if self._c.display:
            self._c.test.XTestFakeButtonEvent(self._c.display, button, down, 0)
            self._c.flush()


class XTestKeys:
    """Implements the ``KeyOutput`` port on X11."""

    def __init__(self) -> None:
        self._c = Connection()

    def tap(self, key: SystemKey) -> None:
        code = self._c.keycode(_KEYSYMS[key])
        if not code:
            log.warning("This keyboard layout has no key for %s", key.value)
            return
        for down in (True, False):
            self._c.test.XTestFakeKeyEvent(self._c.display, code, down, 0)
        self._c.flush()

    def __del__(self) -> None:
        if hasattr(self, "_c"):
            self._c.close()


class XHotkey:
    """Calls ``callback``, on a thread of its own, whenever the keys are pressed in any program."""

    def __init__(self, modifiers: frozenset[str], key: str, callback: Callable[[], None]) -> None:
        self._callback = callback
        self._modifiers = sum(_MODIFIERS[m] for m in modifiers)
        self._keysym = 0xFFBE + int(key[1:]) - 1 if len(key) > 1 else ord(key.lower())  # XK_F1, or Latin-1
        self._wake = os.pipe()
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        """False if the keys can't be had, e.g. another program holds them."""
        try:
            c = Connection()
        except OSError as exc:
            log.warning("No global shortcut: %s", exc)
            return False
        refused: list[int] = []

        def note(_: int | None, event: Any) -> int:
            refused.append(event.contents.error_code)
            return 0

        handler = _ErrorHandler(note)
        before = c.x.XSetErrorHandler(ctypes.cast(handler, c_void_p))
        code = c.keycode(self._keysym)
        for lock in (0, _CAPS_LOCK, _NUM_LOCK, _CAPS_LOCK | _NUM_LOCK):  # they count as modifiers
            c.x.XGrabKey(c.display, code, self._modifiers | lock, c.root, 0, 1, 1)
        c.x.XSync(c.display, 0)
        c.x.XSetErrorHandler(before)
        if refused or not code:
            c.close()
            return False
        self._thread = threading.Thread(target=self._listen, args=(c,), name="yeddin-shortcut", daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        if self._thread is not None:
            os.write(self._wake[1], b"x")
            self._thread.join(timeout=1.0)
            self._thread = None
        for end in self._wake:
            os.close(end)

    def _listen(self, c: Connection) -> None:
        event = ctypes.create_string_buffer(192)  # XEvent: 24 longs
        socket = c.x.XConnectionNumber(c.display)
        while True:
            while c.x.XPending(c.display):
                c.x.XNextEvent(c.display, event)
                if c_int.from_buffer(event).value == _KEY_PRESS:
                    self._callback()
            if self._wake[0] in select.select([socket, self._wake[0]], [], [])[0]:
                break
        c.close()
