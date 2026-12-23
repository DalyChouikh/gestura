# ruff: noqa
"""TEMPORARY: in the installed Store package, a hand in a stand-in camera has to move the real cursor."""

import ctypes
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

from PySide6.QtGui import QGuiApplication

qt = QGuiApplication([])
u = ctypes.WinDLL("user32")
PICTURES = Path("pictures")
PICTURES.mkdir(exist_ok=True)


def cursor():
    p = wintypes.POINT()
    u.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def picture(name):
    qt.primaryScreen().grabWindow(0).save(str(PICTURES / f"{name}.png"))


def window():
    return u.FindWindowW(None, "Gestura")


def places(seconds=6):
    seen = set()
    end = time.time() + seconds
    while time.time() < end:
        seen.add(cursor())
        time.sleep(0.05)
    return f"{len(seen)} places, x {min(p[0] for p in seen)}-{max(p[0] for p in seen)}, y {min(p[1] for p in seen)}-{max(p[1] for p in seen)}"


subprocess.run(["explorer.exe", sys.argv[1]], check=False)
for _ in range(120):
    if (hwnd := window()) and u.IsWindowVisible(hwnd):
        break
    time.sleep(0.5)
time.sleep(6)
r, o = wintypes.RECT(), wintypes.POINT()
u.GetClientRect(hwnd, ctypes.byref(r))
u.ClientToScreen(hwnd, ctypes.byref(o))
w, h = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
print("window", o.x, o.y, r.right, r.bottom, "screen", w, h, "dpi", u.GetDpiForWindow(hwnd))
picture("store-1-start")
k = u.GetDpiForWindow(hwnd) / 96
x, y = o.x + r.right / 2 - 55 * k, o.y + r.bottom - 58 * k
print("rests:", places(2))
u.SetCursorPos(int(x), int(y))
time.sleep(0.5)
u.mouse_event(2, 0, 0, 0, 0)
time.sleep(0.1)
u.mouse_event(4, 0, 0, 0, 0)
time.sleep(12)
picture("store-2-tracking")
print("with the hand:", places())
u.PostMessageW(hwnd, 0x10, 0, 0)
time.sleep(3)
print("closed, visible:", bool(u.IsWindowVisible(hwnd)), "| goes on:", places())
picture("store-3-closed")
