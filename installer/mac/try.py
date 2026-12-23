"""Installs Gestura from its disk image and uses it the way people do: open it, press Start, close it, open it again,
quit. On a Mac that is nobody's.

    python installer/mac/try.py
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMAGE, APP = "/tmp/gestura-image", "/Applications/Gestura.app"  # noqa: S108


def run(*command: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=90)  # noqa: S603
    return (done.stdout + done.stderr).strip()


def in_process(process: str, what: str) -> str:
    return run("/usr/bin/osascript", "-e", f'tell application "System Events" to tell process "{process}" to {what}')


def shown() -> bool:
    return in_process("Gestura", 'exists window "Gestura"') == "true"


def running() -> str:
    return run("/usr/bin/pgrep", "-f", f"{APP}/Contents/MacOS/Gestura")


def check(what: str, condition: Callable[[], bool], seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            print(in_process("Gestura", "get entire contents"))
            raise SystemExit(f"NOT TRUE: {what}")
        time.sleep(0.3)
    print("ok:", what, flush=True)


def main() -> None:
    disk = next((ROOT / "dist").glob("*.dmg"))
    run("/usr/bin/hdiutil", "attach", "-nobrowse", "-mountpoint", IMAGE, str(disk))
    run("/usr/bin/ditto", f"{IMAGE}/Gestura.app", APP)
    run("/usr/bin/hdiutil", "detach", IMAGE)
    check("it installs", Path(APP).exists)
    check("its signature is whole", lambda: "satisfies" in run("/usr/bin/codesign", "--verify", "--deep", "-vv", APP))

    run("/usr/bin/open", APP)
    check("the window opens", shown, 60)
    first = running()
    in_process("Gestura", 'click button "Start" of window "Gestura"')
    asked = 'exists button "Allow" of window 1'
    check("Start makes macOS ask for the camera", lambda: in_process("UserNotificationCenter", asked) == "true")
    in_process("UserNotificationCenter", 'click (first button of window 1 whose name starts with "Don")')

    in_process("Gestura", 'click (first button of window "Gestura" whose subrole is "AXCloseButton")')
    check("closing hides the window", lambda: not shown())
    time.sleep(3)
    check("and Gestura stays, in the menu bar", lambda: running() == first)
    run("/usr/bin/open", APP)
    check("opening it again shows the window", shown)
    check("of the same Gestura", lambda: running() == first)
    run("/usr/bin/osascript", "-e", 'tell application "Gestura" to quit')
    check("Quit ends it, and nothing of it is left", lambda: not running())


if __name__ == "__main__":
    main()
