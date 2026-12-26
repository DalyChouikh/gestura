"""Guided capture of hand landmarks for tuning the mouse controller (see tools/analyze_capture.py).

Shows the webcam with on-screen instructions and records, for every frame, the hand landmarks (image and world
coordinates), handedness and confidence. No image is saved.

    python tools/capture.py                   # mouse script, about 2 minutes
    python tools/capture.py --script sleep    # fist (sleep gesture) vs pinches and normal use, about 1 minute
    python tools/capture.py --script everyday --hand left    # flicks and clicks without a cue, about 4 minutes
    python tools/capture.py --out x.npz

Recordings are saved to %LOCALAPPDATA%\\Yeddin\\captures\\ unless --out is given. Esc stops early and keeps the
finished steps. For training data, use tools/record_gestures.py instead.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from _guided import Step, run_guided

from yeddin.core.logging_setup import configure_logging
from yeddin.core.paths import data_dir
from yeddin.domain.hand import Handedness
from yeddin.infrastructure.recordings import NO_SEGMENT, LabelKind, Segment

READY_S = 3.0


def _pose(name: str, seconds: float, instruction: str) -> Segment:
    return Segment(name, name, LabelKind.POSE, seconds, instruction)


SCRIPTS = {
    "mouse": (
        _pose("open_palm", 6, "Hold an OPEN PALM still (this wakes the mouse)"),
        _pose("point_still", 8, "POINT with your index finger, keep your hand STILL"),
        _pose("point_move", 12, "POINT and move SLOWLY around the dashed box. No pinching"),
        _pose("pinch_index", 12, "Pinch thumb + INDEX about once per second (left clicks)"),
        _pose("pinch_middle", 12, "Pinch thumb + MIDDLE about once per second (right clicks)"),
        _pose("drag", 12, "Pinch thumb + index, HOLD it, move, release. Repeat"),
        _pose("natural", 15, "Use your hand naturally: point, move, turn it. NO pinches"),
    ),
    "sleep": (
        _pose("fist_hold", 8, "Make a FIST (thumb folded over your fingers) and HOLD it"),
        _pose("fist_cycles", 15, "Open your hand, then close it into a FIST for ~1 s. Repeat"),
        _pose("pinch_hold", 10, "Pinch thumb + INDEX and HOLD it while moving (like a drag)"),
        _pose("pinch_middle_hold", 8, "Pinch thumb + MIDDLE and HOLD it"),
        _pose("natural", 15, "Use your hand naturally: move, turn, point. NO fist, NO pinches"),
    ),
    # A cue makes people hold their hand still and flick from there. These say what to do and how often, not when.
    "everyday": (
        _pose("flick_up", 25, "NEXT video, 8 times: flick UP, when you like"),
        _pose("flick_down", 25, "PREVIOUS video, 8 times: flick DOWN, when you like"),
        _pose("flick_left", 20, "Previous track, 6 times: flick LEFT, when you like"),
        _pose("flick_right", 20, "Next track, 6 times: flick RIGHT, when you like"),
        _pose("point_fast", 25, "Point and move FAST, palm to the camera. NO clicks"),
        _pose("click", 25, "Move, then CLICK (thumb + index), 8 times"),
        _pose("right_click", 20, "Move, then TAP the middle finger, 6 times"),
        _pose("drag_fast", 20, "DRAG something fast, 5 times: pinch, move, let go"),
        _pose("natural", 25, "Point, talk, rest your hand. NO flicks, NO clicks"),
    ),
}


def schedule(segments: tuple[Segment, ...]) -> list[Step]:
    steps: list[Step] = []
    for i, segment in enumerate(segments):
        steps.append(Step(NO_SEGMENT, READY_S, f"Get ready ({i + 1}/{len(segments)}): {segment.instruction}"))
        steps.append(Step(i, segment.seconds, segment.instruction))
    return steps


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--script", choices=sorted(SCRIPTS), default="mouse", help="which guided steps to record")
    parser.add_argument("--hand", choices=("left", "right"), help="the hand you use (the one in Yeddin's settings)")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    hand = Handedness(args.hand.capitalize()) if args.hand else None
    name = "-".join(filter(None, (args.script, args.hand)))
    out = args.out or data_dir() / "captures" / time.strftime(f"capture-{name}-%Y%m%d-%H%M%S.npz")
    configure_logging("WARNING")
    segments = SCRIPTS[args.script]
    return run_guided(schedule(segments), segments, out, {"script": args.script}, hand)


if __name__ == "__main__":
    raise SystemExit(main())
