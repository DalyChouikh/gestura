"""Closes Yeddin's real window while the camera runs and tells what is left on the desktop, for test_overlay.py.

Prints what happened line by line, and as the last line what was seen after each step, as JSON.
"""

import json
import sys
import time

from PySide6.QtCore import QRect

from yeddin.application.gesture_control import ControlState, ControlStatus
from yeddin.core.settings import InterfaceSettings, Settings
from yeddin.domain.gestures import Pose
from yeddin.ui.app import App, Interface, prepare
from yeddin.ui.backend import Phase

prepare()
app = App(sys.argv)
app.setQuitOnLastWindowClosed(False)
interface = Interface(Settings(interface=InterfaceSettings(stay_explained=True)), lambda _: None)
backend, window, capsule = interface.backend, interface.window, interface.island
backend.has_tray = lambda: True
seen = {}


def wait(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def close():
    """As a click on the window's X does it."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.PostMessageW(ctypes.c_void_p(int(window.winId())), 0x0010, 0, 0)  # WM_CLOSE
    else:
        window.close()


def look(step):
    """What is on the screen where the capsule belongs: its dark middle, and how many colours."""
    area = QRect(capsule.x() + capsule.width() - 80, capsule.y() + capsule.height() - 72, 40, 40)
    picture = capsule.screen().grabWindow(0, area.x(), area.y(), area.width(), area.height()).toImage()
    colors = {picture.pixel(x, y) for x in range(0, picture.width(), 4) for y in range(0, picture.height(), 4)}
    seen[step] = {
        "window": window.isVisible(),
        "capsule": capsule.isVisible(),
        "edges": interface.overlay.edges.shown is not None,
    }  # fmt: skip
    focus = app.focusWindow()
    print(
        step, seen[step], "active", window.isActive(), "focus", focus and (focus.title() or type(focus).__name__),
        "wanted", capsule.property("wanted"), "exposed", capsule.isExposed(), "opacity", capsule.opacity(),
        "at", capsule.geometry().getRect(), "colours", len(colors), f"{picture.pixel(20, 20):08x}", flush=True,
    )  # fmt: skip


def show(*status, **more):
    backend.doing.show(ControlStatus(*status, **more))


window.activeChanged.connect(lambda: print("  active", window.isActive(), flush=True))
app.focusWindowChanged.connect(lambda w: print("  focus", w and type(w).__name__, w is window, flush=True))
capsule.visibleChanged.connect(lambda shown: print("  capsule", shown, flush=True))
wait(1)
interface.open()
wait(0.8)
look("open")
backend._set_phase(Phase.LIVE)
show(ControlState.MOUSE)
wait(0.8)
show(ControlState.SLEEPING)
wait(0.8)
look("asleep")
close()
wait(1.5)
look("closed")
show(ControlState.SLEEPING, Pose.OPEN_PALM, 0.5, ControlState.MOUSE)
wait(0.5)
show(ControlState.MOUSE)
wait(1)
look("awake")
interface.open()
wait(1)
look("opened again")
close()
wait(1)
look("closed again")
show(ControlState.DISABLED)
wait(1)
look("control off")
show(ControlState.MOUSE)
wait(1)
look("control on")
backend._set_phase(Phase.IDLE)
backend.doing.clear()
wait(1)
look("camera off")
interface.close()
print(json.dumps(seen))
