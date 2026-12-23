# ruff: noqa
"""TEMPORARY: play.googleapis.com is this computer now (see the workflow). Who calls?"""

import shutil, socket, subprocess, sys, threading, time
from pathlib import Path

calls = 0
server = socket.create_server(("0.0.0.0", 443))


def listen():
    global calls
    while True:
        c, _ = server.accept()
        calls += 1
        c.close()


threading.Thread(target=listen, daemon=True).start()
print("play.googleapis.com is", socket.gethostbyname("play.googleapis.com"))
sys.path.insert(0, "installer")
import build
import mediapipe

CLOSE = """
import time, numpy as np
from gestura.core.settings import Settings
from gestura.bootstrap import build_tracker
t = build_tracker(Settings())
for n in range(1, 90): t.detect(np.full((720, 960, 3), n, np.uint8), n * 33)
a = time.time(); t.close(); print("  closing took %.2f s" % (time.time() - a), flush=True)
"""


def run(name, *command):
    before, start = calls, time.time()
    done = subprocess.run(command, capture_output=True, text=True, timeout=120)
    seconds = time.time() - start
    time.sleep(4)
    print(f"RESULT {name}: exit {done.returncode}, {seconds:.1f} s, calls to Google: {calls - before}")
    print("\n".join(l for l in done.stdout.splitlines() if "closing" in l), flush=True)


run("as Google made it, self-test", sys.executable, "-m", "gestura", "--self-test", "build/a")
run("as Google made it", sys.executable, "-c", CLOSE)
run("the package, self-test", str(build.executable()), "--self-test", "build/b")
[library] = (Path(mediapipe.__file__).parent / "tasks" / "c").glob("libmediapipe.*")
shutil.copyfile(build.BUILD / "mediapipe" / library.name, library)
if sys.platform == "darwin":
    subprocess.run(["codesign", "-f", "-s", "-", str(library)], check=True)
run("the changed library", sys.executable, "-c", CLOSE)
