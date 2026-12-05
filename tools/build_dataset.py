"""Builds the training dataset from the recordings listed in dataset/recordings.toml.

    python tools/build_dataset.py                    # -> %LOCALAPPDATA%/Gestura/datasets/gestura-<stamp>.npz
    python tools/build_dataset.py --out dataset.npz

Only the listed recordings are used, and from each only the listed kinds of segment, so a flawed session can't slip
in. The inputs are computed by gestura.domain.features, the same code live inference uses. The output is one .npz
for the training notebook; its layout is in docs/DATASET.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt
from record_gestures import POSES, SWIPES

from gestura import __version__
from gestura.core.paths import data_dir
from gestura.domain.features import (
    FEATURES_VERSION,
    MOTION_SECONDS,
    MOTION_STEPS,
    POSE_SIZE,
    motion_window,
    pose_vector,
)
from gestura.domain.hand import FloatArray, Handedness
from gestura.infrastructure.model_store import sha256_of
from gestura.infrastructure.recordings import LabelKind, Recording

MANIFEST = Path(__file__).resolve().parents[1] / "dataset" / "recordings.toml"
FORMAT = 1

NONE = "none"  # the motion model's "no swipe" class
POSE_CLASSES = tuple(p.label for p in POSES)
MOTION_CLASSES = (NONE, *(label for label, _, _ in SWIPES))
SWIPE_DIRECTIONS = {label: np.array(direction) for label, _, direction in SWIPES}  # as the user sees it

NONE_STRIDE_MS = 100  # between two 'none' windows
#: A swipe must move the knuckle centre at least this far (fraction of the image); measured swipes moved 0.12-0.46.
MIN_SWIPE_TRAVEL = 0.08
#: The return movement has started once the hand is back under this fraction of the swipe's distance.
RETURN_FRACTION = 0.9
_KNUCKLES = [5, 9, 13, 17]


@dataclass(frozen=True, slots=True)
class Source:
    file: str
    use: frozenset[LabelKind]
    note: str = ""


def load_manifest(path: Path = MANIFEST) -> list[Source]:
    entries = tomllib.loads(path.read_text(encoding="utf-8")).get("recording", [])
    sources = [Source(e["file"], frozenset(LabelKind(u) for u in e["use"]), e.get("note", "")) for e in entries]
    if not sources:
        raise ValueError(f"{path} lists no recording")
    return sources


@dataclass
class Samples:
    """Inputs, class indices, and a group per sample: '<participant>/<segment>', for splits that keep a segment's
    strongly correlated frames on the same side."""

    x: list[FloatArray] = field(default_factory=list)
    y: list[int] = field(default_factory=list)
    group: list[str] = field(default_factory=list)

    def add(self, x: FloatArray, y: int, group: str) -> None:
        self.x.append(x)
        self.y.append(y)
        self.group.append(group)

    def arrays(self, shape: tuple[int, ...]) -> tuple[FloatArray, npt.NDArray[np.int16], npt.NDArray[np.str_]]:
        x = np.stack(self.x) if self.x else np.empty((0, *shape), np.float32)
        return x.astype(np.float32), np.asarray(self.y, np.int16), np.asarray(self.group, dtype=np.str_)


def pose_samples(rec: Recording, participant: str, out: Samples) -> None:
    """Every frame with a hand, in every pose segment."""
    found = rec.found()
    for i, seg in enumerate(rec.segments):
        if seg.kind is not LabelKind.POSE:
            continue
        for k in np.flatnonzero((rec.segment == i) & found):
            hand = Handedness(str(rec.handedness[k]))
            x = pose_vector(rec.image[k], rec.aspect, hand, mirrored=rec.mirrored)
            out.add(x, POSE_CLASSES.index(seg.label), f"{participant}/{seg.name}")


def swipe_extent(rec: Recording, segment: int) -> tuple[float, float, float] | None:
    """(onset, done, back) times in ms of the swipe in ``segment``: when the hand passed 10% and 90% of its distance
    along the asked direction, and the last frame before it came back under ``RETURN_FRACTION`` of that distance.
    None if it moved too little."""
    idx = np.flatnonzero((rec.segment == segment) & rec.found())
    if len(idx) < 2:
        return None
    centre = rec.image[idx][:, _KNUCKLES, :2].mean(axis=1)
    if not rec.mirrored:
        centre[:, 0] *= -1  # as the user sees it
    travel = (centre - centre[0]) @ SWIPE_DIRECTIONS[rec.segments[segment].label]
    peak = int(np.argmax(travel))
    if travel[peak] < MIN_SWIPE_TRAVEL:
        return None
    t = rec.t_ms[idx].astype(float)
    onset = t[np.argmax(travel > 0.1 * travel[peak])]
    done = t[np.argmax(travel > 0.9 * travel[peak])]
    back = travel[peak:] < RETURN_FRACTION * travel[peak]
    last = peak + int(np.argmax(back)) - 1 if back.any() else len(t) - 1
    return onset, done, float(t[last])


def _window_ends(t_ms: npt.NDArray[np.int64], first: float, last: float, stride_ms: float | None = None) -> list[float]:
    """Frame times in [first, last]: all of them, or the first one at or after every ``stride_ms`` step."""
    times = t_ms[(t_ms >= first) & (t_ms <= last)]
    if stride_ms is None or not len(times):
        return [float(t) for t in times]
    steps = np.arange(first, last + 1e-6, stride_ms)
    picked = np.searchsorted(times, steps)
    return [float(times[i]) for i in np.unique(picked[picked < len(times)])]


def motion_samples(rec: Recording, participant: str, use: frozenset[LabelKind], out: Samples) -> list[str]:
    """Swipe windows that hold the whole swipe and none of the return; 'none' windows inside every other used
    segment (idle, no_swipe, and the pose segments, whose hands move without swiping).

    Returns the swipe segments that gave no window, each with the reason."""
    window_ms = MOTION_SECONDS * 1000
    dropped: list[str] = []
    for i, seg in enumerate(rec.segments):
        if seg.kind not in use:
            continue
        times = rec.t_ms[rec.segment == i]
        if seg.label in SWIPE_DIRECTIONS:
            extent = swipe_extent(rec, i)
            if extent is None:
                dropped.append(f"{participant}/{seg.name}: moved less than {MIN_SWIPE_TRAVEL} of the image")
                continue
            onset, done, back = extent
            ends = _window_ends(rec.t_ms, done, min(onset + window_ms, back))
            label = MOTION_CLASSES.index(seg.label)
        else:
            ends = _window_ends(times, times[0] + window_ms, times[-1], NONE_STRIDE_MS) if len(times) else []
            label = MOTION_CLASSES.index(NONE)
        windows = [motion_window(rec.t_ms, rec.image, end, rec.aspect, mirrored=rec.mirrored) for end in ends]
        for window in windows:
            if window is not None:
                out.add(window, label, f"{participant}/{seg.name}")
        if seg.label in SWIPE_DIRECTIONS and all(w is None for w in windows):
            dropped.append(f"{participant}/{seg.name}: hand out of view too long")
    return dropped


def build(sources: list[Source], recordings_dir: Path, out: Path) -> dict[str, object]:
    poses, motions = Samples(), Samples()
    used, dropped = [], []
    for source in sources:
        path = recordings_dir / source.file
        rec = Recording.load(path)
        participant = str(rec.meta["participant"])
        if LabelKind.POSE in source.use:
            pose_samples(rec, participant, poses)
        dropped += motion_samples(rec, participant, source.use, motions)
        used.append(
            {"file": source.file, "sha256": sha256_of(path), "participant": participant, "use": sorted(source.use)}
        )
    pose_x, pose_y, pose_group = poses.arrays((POSE_SIZE,))
    motion_x, motion_y, motion_group = motions.arrays((MOTION_STEPS, POSE_SIZE))
    meta: dict[str, object] = {
        "format": FORMAT,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "version": __version__,
        "features_version": FEATURES_VERSION,
        "motion_seconds": MOTION_SECONDS,
        "motion_steps": MOTION_STEPS,
        "pose_classes": list(POSE_CLASSES),
        "motion_classes": list(MOTION_CLASSES),
        "sources": used,
        "dropped": dropped,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        pose_x=pose_x,
        pose_y=pose_y,
        pose_group=pose_group,
        motion_x=motion_x,
        motion_y=motion_y,
        motion_group=motion_group,
        meta=np.asarray(json.dumps(meta)),
    )
    return meta


def print_summary(path: Path) -> None:
    with np.load(path) as z:
        meta = json.loads(str(z["meta"]))
        for kind in ("pose", "motion"):
            y, groups = z[f"{kind}_y"], z[f"{kind}_group"]
            participants = sorted({g.split("/")[0] for g in groups})
            print(f"\n{kind} samples: {len(y)}, input {z[f'{kind}_x'].shape[1:]}, participants {participants}")
            counts = Counter(int(v) for v in y)
            for n, name in enumerate(meta[f"{kind}_classes"]):
                segments = len({g for g, v in zip(groups, y, strict=True) if v == n})
                print(f"  {name:>14}  {counts[n]:>6} samples  from {segments:>3} segments")
    if meta["dropped"]:
        print("\nSwipes left out:")
        for line in meta["dropped"]:
            print(f"  {line}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--recordings", type=Path, default=data_dir() / "recordings")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    out = args.out or data_dir() / "datasets" / f"gestura-{time.strftime('%Y%m%d-%H%M%S')}.npz"
    try:
        build(load_manifest(args.manifest), args.recordings, out)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Could not build the dataset: {exc}")
        return 1
    print(f"Saved {out}")
    print_summary(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
