# ruff: noqa
"""TEMPORARY: which address does Windows give up on at once?"""

import subprocess, sys
from pathlib import Path

sys.path.insert(0, "installer")
import build
import mediapipe

CLOSE = """
import sys, time, numpy as np
from gestura.core.settings import Settings
from gestura.bootstrap import build_tracker
for k in range(3):
    t = build_tracker(Settings())
    for n in range(1, 60): t.detect(np.full((720, 960, 3), n, np.uint8), n * 33)
    a = time.time(); t.close(); print("closing took %.2f s" % (time.time() - a), flush=True)
"""
build.BUILD.mkdir(exist_ok=True)
build.ensure_model(build.HAND_LANDMARKER, build.BUILD)
[library] = (Path(mediapipe.__file__).parent / "tasks" / "c").glob("libmediapipe.*")
content = library.read_bytes()
for start in (
    b"https://127.0.0.1:1/",
    b"https://0.0.0.0:1/",
    b"https://0.0.0.0/",
    b"https://255.255.255.255/",
    b"https://[::]:1/",
    b"none://off/",
    b"https:///",
    b"off",
):
    new = start.ljust(len(build._REPORTS_TO), b"x")
    library.write_bytes(content.replace(build._REPORTS_TO, new))
    try:
        done = subprocess.run([sys.executable, "-c", CLOSE], capture_output=True, text=True, timeout=60)
        print(
            "RESULT",
            new.decode(),
            done.returncode,
            done.stdout.split(),
            done.stderr[-300:] if done.returncode else "",
            flush=True,
        )
    except subprocess.TimeoutExpired:
        print("RESULT", new.decode(), "hangs", flush=True)
