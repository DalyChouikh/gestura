"""Temporary: real clicks on the window's X on Windows, with other programs in front."""
import base64, ctypes, subprocess, sys, time
import numpy as np
from PySide6.QtCore import QBuffer, QIODevice, QPoint, QRect, QTimer
from PySide6.QtGui import QCursor
from yeddin.application.gesture_control import ControlState, ControlStatus
from yeddin.core.settings import Settings
from yeddin.domain.gestures import Pose
from yeddin.ui.app import App, Interface, prepare
from yeddin.ui.backend import Phase

OTHER = """
import sys
from PySide6.QtWidgets import QApplication, QLabel
a = QApplication(sys.argv); w = QLabel("another program"); w.setGeometry(20, 40, 300, 200); w.show(); w.activateWindow(); a.exec()
"""
prepare()
app = App(sys.argv); app.setQuitOnLastWindowClosed(False)
i = Interface(Settings(), lambda _: None)
b, w, c = i.backend, i.window, i.island
b.has_tray = lambda: True
u = ctypes.windll.user32
u.GetForegroundWindow.restype = ctypes.c_void_p
def wait(s):
    e = time.monotonic() + s
    while time.monotonic() < e: app.processEvents(); time.sleep(0.004)
def front():
    h = u.GetForegroundWindow(); t = ctypes.create_unicode_buffer(80); u.GetWindowTextW(ctypes.c_void_p(h), t, 80); return t.value
def click(x, y, hold=0.08):
    QCursor.setPos(x, y); wait(0.15); u.mouse_event(2, 0, 0, 0, 0); wait(hold); u.mouse_event(4, 0, 0, 0, 0)
def on_x():
    g = w.geometry(); return g.right() - 22, g.top() + 15
def look(step):
    f = app.focusWindow()
    r = c.geometry()
    p = c.screen().grabWindow(0, r.right() - 79, r.bottom() - 71, 40, 40).toImage()
    shown = len({p.pixel(x, y) for x in range(0, 40, 4) for y in range(0, 40, 4)})
    bad = (not w.isVisible()) and b.live and not c.isVisible()
    print(f"{'BUG ' if bad else '    '}{step:44} window={w.isVisible()} active={w.isActive()} focus={f and type(f).__name__} wanted={c.property('wanted')} capsule={c.isVisible()} px={p.pixel(20,20):08x}/{shown} front={front()!r}", flush=True)
state = [ControlStatus(ControlState.MOUSE)]
QTimer(app, interval=33, timeout=lambda: b.doing.show(state[0])).start()
def show(*a): state[0] = ControlStatus(*a)
wait(1); w.setPosition(60, 60) ; i.open(); wait(0.7)
g = w.geometry(); b._set_phase(Phase.LIVE); wait(0.6); look("live")
pic = w.screen().grabWindow(0, g.x(), g.y(), g.width(), 34).toImage()
for x in (0, g.width() - 160):
    buf = QBuffer(); buf.open(QIODevice.OpenModeFlag.WriteOnly); pic.copy(QRect(x, 0, 160, 34)).save(buf, "PNG"); print("PNG", base64.b64encode(bytes(buf.data())).decode(), flush=True)

def round_(name, before=lambda: None, hold=0.08):
    show(ControlState.MOUSE); i.open(); wait(0.6)
    show(ControlState.SLEEPING); wait(0.5)
    before()
    look(f"{name}: before closing")
    click(*on_x(), hold); wait(1.3); look(f"{name}: closed")
    show(ControlState.SLEEPING, Pose.OPEN_PALM, 0.5, ControlState.MOUSE); wait(0.5)
    show(ControlState.MOUSE); wait(0.8); look(f"{name}: awake")
round_("window in front")
round_("window in front, quick click", hold=0.0)
others = []
def other():
    others.append(subprocess.Popen([sys.executable, "-c", OTHER])); wait(2.5)
    click(120, 160) if front() != "another program" else None; wait(0.4)
round_("another program in front", other)
round_("another in front, quick click", lambda: (click(100, 50), wait(0.4)), hold=0.0)
def menu_then():
    i.tray.menu.popup(QPoint(700, 500)); wait(0.6); look("   menu open"); i.tray.menu.close(); wait(0.5)
round_("tray menu opened and closed before", menu_then)
def menu_after():
    i.tray.menu.popup(QPoint(700, 500)); wait(0.6); i.tray.menu.close(); wait(0.6); look("tray menu opened and closed after closing")
menu_after()
def opened_from_menu():
    w.hide(); b.shown = False; wait(0.4); i.tray.menu.popup(QPoint(700, 500)); wait(0.5); i.tray.menu.actions()[0].trigger(); i.tray.menu.close(); wait(0.8)
round_("opened from the tray menu", opened_from_menu)
def minimized():
    w.showMinimized(); wait(0.8); look("   minimized"); i.open(); wait(0.8)
round_("minimized and back", minimized)
def maximized():
    w.showMaximized(); wait(0.8)
round_("maximized", maximized)
w.showNormal(); wait(0.5)
def twice():
    i.open(); i.open(); wait(0.05)
round_("opened twice, closed at once", twice)
for k in range(6):
    i.open(); wait(0.02 * k); u.PostMessageW(ctypes.c_void_p(int(w.winId())), 0x10, 0, 0); wait(1); look(f"closed {20*k} ms after opening")
b._set_phase(Phase.IDLE); i.close()
for o in others: o.kill()
