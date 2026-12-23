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
    from gestura.infrastructure.mac import QuartzPointer, cocoa_class, cursor, display_under_cursor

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
    click(left + width / 2 - 55, top + height - 58)  # Allow
    time.sleep(4)
    picture("mac-4-asked-for-control")
    print("the way to the switch:", press("universalAccessAuthWarn", "Open System Settings"))
    time.sleep(6)
    picture("mac-5-the-list")
    here = cursor()
    time.sleep(1)
    print("before the switch is on, the cursor rests:", here == cursor())

    def watch(when: str) -> bool:
        places = []
        for _ in range(80):
            places.append(cursor())
            time.sleep(0.05)
        xs, ys = zip(*places, strict=True)
        print(f"{when}: {len(set(places))} places, x {min(xs):.0f}-{max(xs):.0f}, y {min(ys):.0f}-{max(ys):.0f}")
        return len(set(places)) > 5

    def gestura() -> str:
        return run("bash", "-c", "ps -axo pid,command | grep '[A]pplications/Gestura.app/Contents/MacOS'")

    database = "/Library/Application Support/com.apple.TCC/TCC.db"
    query = "SELECT service, client, auth_value FROM access WHERE client LIKE '%gestura%'"
    click(825, 249)  # the switch beside Gestura
    time.sleep(3)
    click(455 / 900 * 1024, 354 / 900 * 1024 - 7)  # the name in the question for a password
    time.sleep(0.5)
    print(script('tell application "System Events" to keystroke "a" using command down'))
    time.sleep(1)
    print(script('tell application "System Events" to key code 51'))  # delete
    time.sleep(1)
    print(script('tell application "System Events" to keystroke "helper"'))
    print(script('tell application "System Events" to key code 48'))
    time.sleep(0.5)
    print(script('tell application "System Events" to keystroke "gestura"'))
    picture("mac-5a-password")
    time.sleep(1)
    print(script('tell application "System Events" to key code 36'))
    time.sleep(3)
    picture("mac-5b-switched")
    print("the switch:", run("sudo", "sqlite3", database, query))
    time.sleep(9)
    picture("mac-6-it-starts")
    if not watch("after the switch"):
        print("in the database:", run("bash", str(ROOT / "allow.sh")))
        time.sleep(5)
        if not watch("after the database"):
            print(script('tell application "Gestura" to quit'))
            time.sleep(3)
            print(run("open", str(APP)))
            time.sleep(6)
            click(left + width / 2 - 55, top + height - 58)
            time.sleep(9)
            picture("mac-6b-started-anew")
            watch("after a new start")

    red = 'click (first button of window "Gestura" whose subrole is "AXCloseButton")'
    print(script(f'tell application "System Events" to tell process "Gestura" to {red}'))
    time.sleep(3)
    picture("mac-7-closed")
    here = cursor()
    time.sleep(1)
    print("after closing:", gestura(), "| windows:", windows(), "| the cursor goes on:", here != cursor())
    print(run("open", str(APP)))
    time.sleep(3)
    picture("mac-8-opened-again")
    print("after opening again:", gestura(), "| windows:", windows())
    print(script('tell application "Gestura" to quit'))
    time.sleep(4)
    here = cursor()
    time.sleep(1)
    print("after quitting:", gestura() or "nothing left", "| the cursor rests:", here == cursor())


def press(process: str, button: str) -> str:
    return script(
        f'tell application "System Events" to tell process "{process}" to click button "{button}" of window 1'
    )


if __name__ == "__main__":
    main()
