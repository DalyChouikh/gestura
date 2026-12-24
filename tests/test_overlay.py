"""The status on the desktop, with real windows on a real desktop."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def seen(tmp_path_factory):
    if not os.environ.get("YEDDIN_DESKTOP_TESTS"):
        pytest.skip("opens windows; set YEDDIN_DESKTOP_TESTS=1 to run it")
    script = [sys.executable, str(Path(__file__).with_name("overlay_desktop.py"))]
    if sys.platform == "linux":
        script = ["xvfb-run", "-a", "-s", "-screen 0 1600x900x24", *script]
    env = {k: v for k, v in os.environ.items() if k not in {"QT_QPA_PLATFORM", "QT_QUICK_BACKEND"}}
    ended = subprocess.run(script, capture_output=True, text=True, env=env, timeout=90, check=False)  # noqa: S603
    print(ended.stdout, ended.stderr[-3000:])
    assert ended.returncode == 0
    return json.loads(ended.stdout.splitlines()[-1])


def test_the_capsule_is_there_whenever_the_window_is_closed_and_the_camera_runs(seen):
    for step in ("closed", "awake", "closed again", "control on"):
        assert seen[step] == {"window": False, "capsule": True, "edges": True}, step


def test_nothing_is_left_once_the_camera_is_off(seen):
    assert seen["camera off"] == {"window": False, "capsule": False, "edges": False}
