"""Guided recording of labelled gestures, the training data for Gestura's gesture models (milestone 3).

Each person records once per session: about 9.3 minutes of recording at their own pace, or in parts. Only hand
landmarks are saved, never images. Use a short code instead of a name for the participant.

    python tools/record_gestures.py --participant P1                 # poses then motions
    python tools/record_gestures.py --participant P1 --part poses
    python tools/record_gestures.py --participant P1 --part motions
    python tools/record_gestures.py --participant P1 --part noswipe   # only the movements that are not swipes
    python tools/record_gestures.py --participant P1 --poses open_palm,relaxed   # only these poses
    python tools/record_gestures.py --participant P1 --part motions --swipe-hand open   # swipes with an open hand
    python tools/record_gestures.py --participant P1 --part motions --swipe-pace slow   # most swipes slower

Space starts each new gesture, R redoes the current step, Esc stops early and keeps the finished segments.
Files go to %LOCALAPPDATA%/Gestura/recordings/. The protocol and file format are in docs/DATASET.md.
"""

from __future__ import annotations

import argparse
import dataclasses
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from _guided import Gate, Step, duration, load_settings, run_guided

from gestura.core.logging_setup import configure_logging
from gestura.core.paths import data_dir
from gestura.infrastructure.recordings import NO_SEGMENT, LabelKind, Segment


@dataclass(frozen=True, slots=True)
class Pose:
    label: str
    instruction: str
    seconds: float = 4.0
    variant: str = ""  # the same gesture made another accepted way, e.g. a pinch with the other fingers open


#: A model trained on one way of making each pose failed on another session where the same person made some of them
#: differently (e.g. pinches with the other fingers open: 0% recognised). So the accepted ways are recorded too.
POSES = (
    Pose("open_palm", "OPEN PALM: fingers spread WIDE apart, palm to the camera"),
    Pose("fist", "FIST: all fingers closed, thumb folded over them", variant="thumb_over"),
    Pose("fist", "FIST: all fingers closed, thumb along the side", variant="thumb_side"),
    Pose("point", "POINT: only the index up, others folded, thumb over the middle finger but NOT on its tip"),
    Pose("point", "POINT, loose: index up, middle finger half bent, thumb near it but NOT on its tip", variant="loose"),
    Pose("two_fingers", "V SIGN: index and middle up and apart, others folded"),
    Pose("pinch_index", "PINCH: thumb on the INDEX tip, other fingers curled", variant="curled"),
    Pose("pinch_index", "PINCH: thumb on the INDEX tip, other fingers open (OK sign)", variant="open"),
    Pose("pinch_middle", "PINCH: thumb on the MIDDLE tip, INDEX raised, ring and pinky curled", variant="index_up"),
    Pose("pinch_middle", "PINCH: thumb on the MIDDLE tip, INDEX raised, ring and pinky open", variant="index_up_open"),
    Pose(
        "pinch_middle",
        "PINCH: thumb on the MIDDLE tip, middle finger curled into the palm, INDEX raised",
        variant="middle_curled",
    ),
    Pose("thumbs_up", "THUMBS UP: fist, thumb pointing to the ceiling"),
    Pose("thumbs_down", "THUMBS DOWN: fist, thumb pointing to the floor"),
    Pose(
        "relaxed",
        "RELAXED: fingers gently bent, as if holding a ball or resting on the mouse; thumb touches nothing",
        seconds=6.0,
    ),
    Pose(
        "relaxed",
        "RELAXED, loose: index and middle almost straight, ring and pinky curled, not spread wide; "
        "thumb touches nothing",
        variant="loose",
        seconds=6.0,
    ),
)
#: An open palm is spread wide on purpose: it wakes Gestura, and a loose hand with straight fingers close together
#: overlapped it in shape (relaxed read as open palm in 34% of frames, docs/DIFFICULTIES.md). A relaxed hand is
#: half-bent: between a fist (finger reach 0.4-0.8 palm lengths) and an open palm (1.6-2.2).
#: The loose relaxed hand is P2's: index and middle almost straight (reach 1.6-1.8), ring and pinky curled (1.1-1.6),
#: read as open palm in 27% of its frames on a test (round 14, docs/DIFFICULTIES.md); its curled ring and pinky are
#: what tell it from their open palm (ring and pinky 1.6-2.0), not its index and middle.
#: The middle pinch keeps the index raised: with the index and middle tips together, the landmarks can't tell which
#: one the thumb touches (pinch middle read as pinch index, docs/DIFFICULTIES.md, round 4).
#: Point or middle pinch, contact decides (team decision, 2026-12-09): the thumb on the middle fingertip is a middle
#: pinch however bent the middle finger is, as the app's right click reads it. The pose model had learned "middle
#: finger half open" instead: it read a loose point as a middle pinch (63% of a held point's frames) and a point with
#: the thumb on the curled middle tip as a point. Hence the loose point and the curled middle pinch.
POSE_LABELS = tuple(dict.fromkeys(p.label for p in POSES))  # the pose model's classes, in order
#: Each pose is recorded several times with a different movement, so the model sees it from many angles:
#: (name, words, extra seconds). Turned hands were the weakest (72% when held out), so they get longer.
VARIATIONS = (
    ("move", "move it slowly around", 0.0),
    ("depth", "bring it closer, then farther", 0.0),
    ("turn", "turn it slowly: palm to the side, then tilt it forward and back", 2.0),
)
COUNTDOWN_S = 3.0

SWIPE_S = 2.0  # measured: swipes peaked up to 1.4 s after the cue, so 1.5 s cut some off
#: How fast each of the 8 swipes is made: (words, extra seconds). Missed swipes took up to 0.6 s against 0.4 s in the
#: training sessions (docs/DIFFICULTIES.md, round 5), so some are slower and some faster. "A bit" slower only: a very
#: slow one looks like moving the hand to a new place.
SWIPE_PACES = (
    ("", 0.0),
    ("", 0.0),
    ("a bit slower", 0.5),
    ("a bit slower", 0.5),
    ("fast", 0.0),
    ("fast", 0.0),
    ("", 0.0),
    ("", 0.0),
)
#: A session of mostly slower swipes (--swipe-pace slow). The swipes the models miss most are slow ones: their
#: out-stroke takes 0.34-0.50 s (medians) against 0.22-0.30 s in the training sessions, where the slowest tenth starts
#: at 0.46-0.61 s, so the slow end has few examples (docs/DIFFICULTIES.md, round 14). Two stay at the usual pace.
#: Asked only "slower", P1 swiped farther at almost normal speed (peak 4.7 palm lengths/s, the missed slow swipes 2.3),
#: so the words say half speed over the usual distance.
SLOW_PACES = (
    ("slower: half speed, normal distance", 1.0),
    ("slower: half speed, normal distance", 1.0),
    ("", 0.0),
    ("slower: half speed, normal distance", 1.0),
    ("slower: half speed, normal distance", 1.0),
    ("", 0.0),
    ("slower: half speed, normal distance", 1.0),
    ("slower: half speed, normal distance", 1.0),
)
SWIPE_PACE_SETS = {"mixed": SWIPE_PACES, "slow": SLOW_PACES}
SWIPE_REPS = len(SWIPE_PACES)  # every pace set has as many
IDLE_S = 1.0
#: Swipes in a row, the hand coming back between them and no "hold still" in between: swiping twice in a row (next
#: slide, next slide). Every cued swipe above starts from a still hand, and the 1.6 s model missed 13 of the 31 swipes
#: of a session where the hand had just come back from the last one (docs/DIFFICULTIES.md, round 7).
ROW_SWIPES = 6
ROW_S = 10.0
ROW_SUFFIX = "/row"  # the name of a row segment: '<label>/row'; it holds several swipes
#: (label, words, direction as seen by the user: x to their right, y down)
SWIPES = (
    ("swipe_left", "SWIPE LEFT", (-1.0, 0.0)),
    ("swipe_right", "SWIPE RIGHT", (1.0, 0.0)),
    ("swipe_up", "SWIPE UP", (0.0, -1.0)),
    ("swipe_down", "SWIPE DOWN", (0.0, 1.0)),
)
#: How the hand is held while swiping. Swipes are made pointing since 2026-12-07: the held hand shape tells a swipe
#: that is meant from the same movement made without meaning it (docs/DIFFICULTIES.md). 'open' is the older way.
SWIPE_HANDS = {
    "open": "with an open hand",
    "point": "pointing (index up, thumb folded over the middle finger, not on its tip)",
}
#: Movements that are not swipes. The last four are the ones measured to fire swipes in the pauses between steps:
#: the hand moved as far and as fast as a swipe while getting into place (docs/DIFFICULTIES.md, round 3).
NO_SWIPE = (
    ("no_swipe/cursor", "Move your hand like moving the mouse, pinch now and then. NO swipes", 10.0),
    ("no_swipe/free", "Move freely: turn, point, scratch your head, rest. NO swipes", 10.0),
    # pointing arms the swipe gate, so the motion model alone must tell these from swipes
    ("no_swipe/point", "Point at things on the screen and move the pointing hand around slowly. NO swipes", 15.0),
    # pinches arm the swipe gate too (a held point drifts into them), so a quick drag must not be read as a swipe
    (
        "no_swipe/pinch_drag",
        "Pinch thumb and index and drag quickly, as if moving a window: all directions, let go, again. "
        "Then pinch with the middle finger. NO swipes",
        20.0,
    ),
    (
        "no_swipe/reposition",
        "Move your hand to a new place and stop, again and again, all over the image. NO swipes",
        20.0,
    ),
    ("no_swipe/keyboard", "Reach down to the keyboard or the mouse and come back, again and again. NO swipes", 20.0),
    ("no_swipe/talk", "Talk with your hands as in a conversation, wave hello and goodbye. NO swipes", 20.0),
    ("no_swipe/lower", "Lower your hand out of the image and raise it again, touch your face. NO swipes", 15.0),
)


def _intro(text: str) -> list[Step]:
    """Wait for Space with the instruction on screen, then count down."""
    return [
        Step(NO_SEGMENT, 0.0, f"Next: {text}", gate=Gate.KEY),
        Step(NO_SEGMENT, COUNTDOWN_S, f"Get ready: {text}", countdown=True),
    ]


def pose_protocol(labels: frozenset[str] | None = None) -> tuple[list[Segment], list[Step]]:
    """Each new pose waits for Space; its variations follow after a short countdown. ``labels``: only these poses."""
    segments: list[Segment] = []
    steps: list[Step] = []
    for pose in POSES:
        if labels is not None and pose.label not in labels:
            continue
        for n, (key, how, extra) in enumerate(VARIATIONS):
            text = f"{pose.instruction}, {how}"
            name = "/".join(part for part in (pose.label, pose.variant, key) if part)
            seconds = pose.seconds + extra
            segments.append(Segment(name, pose.label, LabelKind.POSE, seconds, text))
            if n == 0:
                steps += _intro(text)
            else:
                steps.append(Step(NO_SEGMENT, COUNTDOWN_S, f"Same pose, now {how}", countdown=True))
            steps.append(Step(len(segments) - 1, seconds, text))
    return segments, steps


class _Protocol:
    """Segments and the steps that record them, numbered from ``first_index``."""

    def __init__(self, first_index: int) -> None:
        self.first_index = first_index
        self.segments: list[Segment] = []
        self.steps: list[Step] = []

    def add(self, segment: Segment, step: Step) -> None:
        self.segments.append(segment)
        self.steps.append(dataclasses.replace(step, segment=self.first_index + len(self.segments) - 1))


def no_swipe_protocol(first_index: int = 0) -> tuple[list[Segment], list[Step]]:
    """Movements that are not swipes, each introduced and started with Space."""
    p = _Protocol(first_index)
    for name, text, seconds in NO_SWIPE:
        p.steps += _intro(text)
        p.add(Segment(name, "no_swipe", LabelKind.MOTION, seconds, text), Step(NO_SEGMENT, seconds, text))
    return p.segments, p.steps


def motion_protocol(
    mirrored: bool, first_index: int = 0, swipe_hand: str = "point", swipe_pace: str = "mixed"
) -> tuple[list[Segment], list[Step]]:
    """Cued swipes, each starting once the hand is visible and still, then the movements that are not swipes.

    ``mirrored``: the preview is a mirror, so 'left' for the user is left on screen. ``swipe_hand``: a key of
    ``SWIPE_HANDS``, how the hand is held while swiping. ``swipe_pace``: a key of ``SWIPE_PACE_SETS``.
    """
    held = SWIPE_HANDS[swipe_hand]
    paces = SWIPE_PACE_SETS[swipe_pace]
    slow = swipe_pace == "slow"
    p = _Protocol(first_index)

    for label, words, (dx, dy) in SWIPES:
        arrow = (dx if mirrored else -dx, dy)
        how = f"{words} {held}, then bring it back to the start. Keep the hand inside the image"
        mix = (
            "most of them at HALF your normal speed over the usual distance, one smooth stroke (say 'one-two')"
            if slow
            else "some a bit slower, some fast"
        )
        p.steps += _intro(f"{how} ({SWIPE_REPS} times, {mix})")
        for rep, (pace, extra) in enumerate(paces, start=1):
            idle = Segment(f"{label}/idle{rep}", "idle", LabelKind.MOTION, IDLE_S, "Hold still")
            p.add(
                idle,
                Step(
                    NO_SEGMENT,
                    IDLE_S,
                    f"{words} {rep}/{SWIPE_REPS}: back to the start, hold still"
                    + (", pointing" if swipe_hand == "point" else ""),
                    "ready...",
                    gate=Gate.STILL,
                ),
            )
            said = f"{words}, {pace}" if pace else words
            seconds = SWIPE_S + extra
            swipe = Segment(f"{label}/{rep}", label, LabelKind.MOTION, seconds, said)
            p.add(swipe, Step(NO_SEGMENT, seconds, f"{said} {rep}/{SWIPE_REPS}", f"{said}!", arrow))
        pace_words = "slower: half speed, normal distance" if slow else "at your own pace"
        row = f"{words} {held} {ROW_SWIPES} times in a row, bringing the hand back between them, {pace_words}"
        p.steps += _intro(row)
        p.add(
            Segment(f"{label}{ROW_SUFFIX}", label, LabelKind.MOTION, ROW_S, row),
            Step(NO_SEGMENT, ROW_S, row, f"{words} x{ROW_SWIPES}!", arrow),
        )
    segments, steps = no_swipe_protocol(first_index + len(p.segments))
    return p.segments + segments, p.steps + steps


def build(
    part: str,
    mirrored: bool,
    poses: frozenset[str] | None = None,
    swipe_hand: str = "point",
    swipe_pace: str = "mixed",
) -> tuple[list[Segment], list[Step]]:
    """The protocol of ``part``; ``poses`` keeps only these poses (and no motions); ``swipe_hand`` and
    ``swipe_pace``, see ``motion_protocol``."""
    if poses is not None:
        if unknown := poses - set(POSE_LABELS):
            raise ValueError(f"unknown poses {sorted(unknown)}, choose from {', '.join(POSE_LABELS)}")
        return pose_protocol(poses)
    if part == "noswipe":
        return no_swipe_protocol()
    segments: list[Segment] = []
    steps: list[Step] = []
    if part in ("poses", "all"):
        segments, steps = pose_protocol()
    if part in ("motions", "all"):
        more_segments, more_steps = motion_protocol(
            mirrored, first_index=len(segments), swipe_hand=swipe_hand, swipe_pace=swipe_pace
        )
        segments += more_segments
        steps += more_steps
    return segments, steps


def participant_code(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,16}", value):
        raise argparse.ArgumentTypeError("use 1-16 letters, digits, '-' or '_' (a code such as P1, not a name)")
    return value


def _labels(value: str) -> frozenset[str]:
    return frozenset(label.strip() for label in value.split(",") if label.strip())


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--participant", type=participant_code, required=True, help="short code, e.g. P1")
    parser.add_argument("--part", choices=("all", "poses", "motions", "noswipe"), default="all")
    parser.add_argument(
        "--poses", type=_labels, help="record only these poses, comma-separated, e.g. open_palm,relaxed"
    )
    parser.add_argument(
        "--swipe-hand", choices=sorted(SWIPE_HANDS), default="point", help="how the hand is held while swiping"
    )
    parser.add_argument(
        "--swipe-pace", choices=sorted(SWIPE_PACE_SETS), default="mixed", help="'slow': most swipes slower"
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.poses is not None and args.part != "all":
        parser.error("--poses records poses only; leave out --part")
    for flag, value, usual in (("--swipe-hand", args.swipe_hand, "point"), ("--swipe-pace", args.swipe_pace, "mixed")):
        if value != usual and (args.poses is not None or args.part not in ("motions", "all")):
            parser.error(f"{flag} is for the swipes: use it with --part motions or all")
    configure_logging("WARNING")

    settings = load_settings()
    try:
        segments, steps = build(args.part, settings.camera.mirror, args.poses, args.swipe_hand, args.swipe_pace)
    except ValueError as error:
        parser.error(str(error))
    part = args.part if args.poses is None else "poses-" + "-".join(sorted(args.poses))
    swipes = args.poses is None and args.part in ("motions", "all")
    if swipes and args.swipe_hand == "point":
        part += "-point"  # the older open-hand files have no suffix
    if swipes and args.swipe_pace != "mixed":
        part += f"-{args.swipe_pace}"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = args.out or data_dir() / "recordings" / f"rec-{args.participant}-{part}-{stamp}.npz"
    hand = settings.control.dominant_hand.value.lower()
    seconds = duration(steps)
    length = f"{seconds / 60:.0f} minutes" if seconds >= 90 else f"{seconds:.0f} seconds"
    print(f"About {length} of recording, at your own pace.")
    print(f"Use your {hand} hand (the mouse hand in Gestura's settings) and keep the whole hand in view.")
    print("Space starts each new gesture, R redoes the current step, Esc stops and keeps finished steps.")
    meta = {"participant": args.participant, "part": part} | (
        {"swipe_hand": args.swipe_hand, "swipe_pace": args.swipe_pace} if swipes else {}
    )
    return run_guided(steps, segments, out, meta)


if __name__ == "__main__":
    raise SystemExit(main())
