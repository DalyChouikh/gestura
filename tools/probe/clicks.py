"""Temporary: real clicks on the window's X on Windows, with other programs in front."""
import base64, ctypes, faulthandler, subprocess, sys, threading, time
faulthandler.dump_traceback_later(170, exit=True)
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
    def press(): u.mouse_event(2, 0, 0, 0, 0); time.sleep(hold); u.mouse_event(4, 0, 0, 0, 0)
    QCursor.setPos(x, y); wait(0.15); threading.Thread(target=press).start(); wait(hold + 0.05)
u.FindWindowExW.restype = ctypes.c_void_p
def qts():
    h, n = None, ctypes.create_unicode_buffer(80)
    while h := u.FindWindowExW(ctypes.c_void_p(int(w.winId())), ctypes.c_void_p(h), None, None):
        u.GetClassNameW(ctypes.c_void_p(h), n, 80)
        if "titlebar" in n.value: return bool(u.IsWindowVisible(ctypes.c_void_p(h)))
def picture(name):
    g = w.geometry(); pic = w.screen().grabWindow(0, g.x(), g.y(), g.width(), 34).toImage()
    for side, x in (("left", 0), ("right", pic.width() - 160)):
        buf = QBuffer(); buf.open(QIODevice.OpenModeFlag.WriteOnly); pic.copy(QRect(x, 0, 160, pic.height())).save(buf, "PNG")
        print("PNG", f"{name}-{side}".replace(" ", "_"), base64.b64encode(bytes(buf.data())).decode(), flush=True)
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
wait(1); w.setGeometry(60, 60, 800, 600); i.open(); wait(0.7)
g = w.geometry(); b._set_phase(Phase.LIVE); wait(0.6); look("live")
print("title", w.property("titleHeight"), "qt's own visible", qts(), "dpr", w.devicePixelRatio(), g, flush=True)
QCursor.setPos(500, 400); wait(0.3); picture("normal")
for name, x in (("over-close", 22), ("over-max", 70), ("over-min", 115)):
    QCursor.setPos(g.right() - x, g.top() + 15); wait(0.4); picture(name)
click(g.right() - 70, g.top() + 15); wait(0.9); QCursor.setPos(500, 400); wait(0.3); print("maximised by a click", w.windowState(), w.property("titleHeight"), qts(), w.geometry(), flush=True); picture("maximised")
g2 = w.geometry(); click(g2.right() - 70, g2.top() + 15); wait(0.9); print("restored by a click", w.windowState(), w.geometry(), qts(), flush=True)
g3 = w.geometry(); click(g3.right() - 115, g3.top() + 15); wait(0.9); print("minimised by a click", w.windowState(), flush=True)
i.open(); wait(0.8); QCursor.setPos(500, 400); wait(0.3); print("back", w.windowState(), qts(), w.geometry(), flush=True); picture("back")
w.resize(w.width() - 40, w.height() - 30); wait(0.4); print("resized", qts(), flush=True); picture("resized")
def drag():
    u.mouse_event(2, 0, 0, 0, 0)
    for _ in range(10): time.sleep(0.02); u.mouse_event(1, 6, 4, 0, 0)
    time.sleep(0.05); u.mouse_event(4, 0, 0, 0, 0)
g = w.geometry(); QCursor.setPos(g.left() + 300, g.top() + 14); wait(0.2); threading.Thread(target=drag).start(); wait(0.8); print("dragged by the title from", g, "to", w.geometry(), flush=True)


from PySide6.QtCore import Qt
i.window.setGeometry(60, 60, 800, 600); i.open(); wait(0.6)
other = subprocess.Popen([sys.executable, "-c", OTHER]); wait(2)
changes = []
w.windowStateChanged.connect(lambda s: changes.append(s))
for hold in (0.0, 0.0, 0.01, 0.03, 0.08):
    done = {"close": 0, "close, other in front": 0, "maximise once": 0, "restore once": 0, "minimise": 0}
    n = 6
    for k in range(n):
        for name in done:
            if name.startswith("close"):
                i.open(); wait(0.25)
                if "other" in name: click(100, 50, 0.05); wait(0.1)
                click(*on_x(), hold); wait(0.3); done[name] += not w.isVisible()
            else:
                i.open(); w.showMaximized() if name == "restore once" else w.showNormal(); wait(0.3); changes.clear()
                g = w.geometry(); click(g.right() - (115 if name == "minimise" else 70), g.top() + 15, hold); wait(0.3)
                want = {"maximise once": Qt.WindowState.WindowMaximized, "restore once": Qt.WindowState.WindowNoState, "minimise": Qt.WindowState.WindowMinimized}[name]
                done[name] += len(changes) == 1 and w.windowState() == want
                if name == "minimise": i.open(); wait(0.2)
    print(f"RATE {hold*1000:3.0f} ms of {n}:", done, flush=True)
b._set_phase(Phase.IDLE); i.close(); other.kill()
