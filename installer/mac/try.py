"""Installs Gestura from its disk image on a Mac that is nobody's, and starts it for the first time: it has to ask for
the camera, then for the mouse. Writes pictures of what the user sees.

    python installer/mac/try.py PICTURES

It clicks with Gestura's own mouse, which GitHub's Macs allow programs to use.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = Path("/Applications/Gestura.app")
PICTURES = Path(sys.argv[1])


def run(*command: str) -> str:
    done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)  # noqa: S603
    return (done.stdout + done.stderr).strip()


def script(text: str) -> str:
    return run("/usr/bin/osascript", "-e", text)


def picture(name: str) -> None:
    run("/usr/sbin/screencapture", "-x", str(PICTURES / f"{name}.png"))


def windows() -> str:
    return script(
        'tell application "System Events" to get {name, position, size} of every window of '
        "(every process whose visible is true)"
    )


def main() -> None:  # noqa: PLR0915
    from gestura.domain.ports import MouseButton
    from gestura.infrastructure.mac import QuartzPointer, cocoa_class, display_under_cursor

    cocoa_class("NSObject")
    PICTURES.mkdir(parents=True, exist_ok=True)
    image = next((ROOT / "dist").glob("*.dmg"))
    print(run("hdiutil", "attach", "-nobrowse", "-mountpoint", "/tmp/gestura-image", str(image)))  # noqa: S108
    print(run("ditto", "/tmp/gestura-image/Gestura.app", str(APP)))  # noqa: S108
    print(run("hdiutil", "detach", "/tmp/gestura-image"))  # noqa: S108
    print(run("codesign", "--verify", "--deep", "--strict", "--verbose=2", str(APP)))
    print(run("spctl", "--assess", "--verbose", str(APP)))
    print(run("open", str(APP)))
    time.sleep(8)
    frame = script(
        'tell application "System Events" to tell process "Gestura" to get {position, size} of window "Gestura"'
    )
    print("window:", frame)
    picture("mac-1-start")
    left, top, width, height = (int(n) for n in frame.replace("{", "").replace("}", "").split(","))
    pointer, display = QuartzPointer(), display_under_cursor()

    def click(x: float, y: float) -> None:
        pointer.move_to((x - display.left) / (display.width - 1), (y - display.top) / (display.height - 1))
        time.sleep(0.3)
        pointer.press(MouseButton.LEFT)
        time.sleep(0.1)
        pointer.release(MouseButton.LEFT)

    click(left + width / 2 - 55, top + height - 58)  # Start
    time.sleep(4)
    print(windows())
    picture("mac-2-after-start")
    print("allow the camera:", press("UserNotificationCenter", "Allow"))
    time.sleep(12)
    picture("mac-3-camera-allowed")
    print(texts())
    click(left + width / 2, top + height - 58)  # whatever button the message offers
    click(left + width / 2 - 55, top + height - 58)
    time.sleep(6)
    picture("mac-4-asked-for-control")
    print(texts())
    for process in ("universalAccessAuthWarn", "System Settings"):
        print(
            process,
            script(f'tell application "System Events" to tell process "{process}" to get entire contents')[:600],
        )
    print(run("bash", "-c", "ps -axo pid,command | grep '[A]pplications/Gestura'"))
    print("allowed by hand:", run("bash", str(ROOT / "allow.sh")))
    print(run("open", str(APP)))
    time.sleep(8)
    picture("mac-5-back-in-gestura")
    print(texts())
    click(left + width / 2 - 55, top + height - 58)
    time.sleep(6)
    picture("mac-6-start-again")
    print(texts())

    def gestura() -> str:
        return run("bash", "-c", "ps -axo pid,command | grep '[A]pplications/Gestura.app/Contents/MacOS'")

    click(left + 13, top + 14)  # the red button
    time.sleep(3)
    picture("mac-7-closed")
    print("after closing:", gestura(), "| windows:", windows())
    print(run("open", str(APP)))
    time.sleep(3)
    picture("mac-8-opened-again")
    print("after opening again:", gestura(), "| windows:", windows())
    print(script('tell application "Gestura" to quit'))
    time.sleep(4)
    print("after quitting:", gestura() or "nothing left")


def press(process: str, button: str) -> str:
    return script(
        f'tell application "System Events" to tell process "{process}" to click button "{button}" of window 1'
    )


def texts() -> str:
    return script(
        'tell application "System Events" to tell process "Gestura" to get {role, name} of every UI element of window 1'
    )


if __name__ == "__main__":
    main()
