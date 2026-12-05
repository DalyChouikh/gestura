"""Guided recording of labelled gestures, the training data for Gestura's gesture models (milestone 3).

Each person records once per session (about 5 minutes, or in two parts). Only hand landmarks are saved, never
images. Use a short code instead of a name for the participant.

    python tools/record_gestures.py --participant P1                 # poses then motions
    python tools/record_gestures.py --participant P1 --part poses    # about 3 minutes
    python tools/record_gestures.py --participant P1 --part motions  # about 2 minutes

Esc stops early and keeps the segments already finished. Files go to %LOCALAPPDATA%\\Gestura\\recordings\\.
The protocol and the file format are described in docs/DATASET.md.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from _guided import Step, duration, load_settings, run_guided

from gestura.core.logging_setup import configure_logging
from gestura.core.paths import data_dir
from gestura.infrastructure.recordings import NO_SEGMENT, LabelKind, Segment

PAUSE_S = 2.5


@dataclass(frozen=True, slots=True)
class Pose:
    label: str
    instruction: str
    seconds: float = 4.0


POSES = (
    Pose("open_palm", "OPEN PALM: fingers spread, palm to the camera"),
    Pose("fist", "FIST: thumb folded over your fingers"),
    Pose("point", "POINT: only the index finger up"),
    Pose("two_fingers", "TWO FINGERS: index and middle up (V sign)"),
    Pose("pinch_index", "PINCH: thumb touching the INDEX fingertip"),
    Pose("pinch_middle", "PINCH: thumb touching the MIDDLE fingertip"),
    Pose("thumbs_up", "THUMBS UP: other fingers folded"),
    Pose("thumbs_down", "THUMBS DOWN: other fingers folded"),
    Pose("relaxed", "RELAXED: hand loose, NONE of the gestures", seconds=6.0),
)
#: Each pose is recorded several times with a different movement, so the model sees it from many angles.
VARIATIONS = (
    ("move", "move it slowly around"),
    ("depth", "bring it closer, then farther"),
    ("turn", "tilt and turn it a little"),
)

SWIPE_REPS = 8
SWIPE_S = 1.5
IDLE_S = 1.0
#: (label, words, direction as seen by the user: x to their right, y down)
SWIPES = (
    ("swipe_left", "SWIPE LEFT", (-1.0, 0.0)),
    ("swipe_right", "SWIPE RIGHT", (1.0, 0.0)),
    ("swipe_up", "SWIPE UP", (0.0, -1.0)),
    ("swipe_down", "SWIPE DOWN", (0.0, 1.0)),
)
NO_SWIPE = (
    ("no_swipe/cursor", "Move your hand like moving the mouse, pinch now and then. NO swipes", 10.0),
    ("no_swipe/free", "Move freely: turn, point, scratch your head, rest. NO swipes", 10.0),
)


def pose_protocol() -> tuple[list[Segment], list[Step]]:
    segments: list[Segment] = []
    steps: list[Step] = []
    for pose in POSES:
        for key, how in VARIATIONS:
            text = f"{pose.instruction}, {how}"
            segments.append(Segment(f"{pose.label}/{key}", pose.label, LabelKind.POSE, pose.seconds, text))
            steps.append(Step(NO_SEGMENT, PAUSE_S, f"Next: {text}"))
            steps.append(Step(len(segments) - 1, pose.seconds, text))
    return segments, steps


def motion_protocol(mirrored: bool, first_index: int = 0) -> tuple[list[Segment], list[Step]]:
    """Cued swipes. ``mirrored``: the preview is a mirror, so 'left' for the user is left on screen."""
    segments: list[Segment] = []
    steps: list[Step] = []

    def add(segment: Segment, step_text: str, cue: str = "", direction: tuple[float, float] | None = None) -> None:
        segments.append(segment)
        steps.append(Step(first_index + len(segments) - 1, segment.seconds, step_text, cue, direction))

    for label, words, (dx, dy) in SWIPES:
        arrow = (dx if mirrored else -dx, dy)
        intro = f"{words} with an open hand when told, {SWIPE_REPS} times. Hold still in between"
        steps.append(Step(NO_SEGMENT, PAUSE_S + 1.0, f"Next: {intro}"))
        for rep in range(1, SWIPE_REPS + 1):
            add(Segment(f"{label}/idle{rep}", "idle", LabelKind.MOTION, IDLE_S, "Hold still"), intro, "ready...")
            add(Segment(f"{label}/{rep}", label, LabelKind.MOTION, SWIPE_S, words), intro, f"{words}!", arrow)
    for name, text, seconds in NO_SWIPE:
        steps.append(Step(NO_SEGMENT, PAUSE_S, f"Next: {text}"))
        add(Segment(name, "no_swipe", LabelKind.MOTION, seconds, text), text)
    return segments, steps


def build(part: str, mirrored: bool) -> tuple[list[Segment], list[Step]]:
    segments: list[Segment] = []
    steps: list[Step] = []
    if part in ("poses", "all"):
        segments, steps = pose_protocol()
    if part in ("motions", "all"):
        more_segments, more_steps = motion_protocol(mirrored, first_index=len(segments))
        segments += more_segments
        steps += more_steps
    return segments, steps


def participant_code(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,16}", value):
        raise argparse.ArgumentTypeError("use 1-16 letters, digits, '-' or '_' (a code such as P1, not a name)")
    return value


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--participant", type=participant_code, required=True, help="short code, e.g. P1")
    parser.add_argument("--part", choices=("all", "poses", "motions"), default="all")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    configure_logging("WARNING")

    settings = load_settings()
    segments, steps = build(args.part, settings.camera.mirror)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = args.out or data_dir() / "recordings" / f"rec-{args.participant}-{args.part}-{stamp}.npz"
    hand = settings.control.dominant_hand.value.lower()
    print(f"About {duration(steps) / 60:.1f} minutes. Use your {hand} hand (the mouse hand in Gestura's settings).")
    print("Keep the whole hand in view. Esc stops early and keeps the finished segments.")
    return run_guided(steps, segments, out, {"participant": args.participant, "part": args.part})


if __name__ == "__main__":
    raise SystemExit(main())
