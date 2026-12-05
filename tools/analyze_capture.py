"""Measure a capture made with ``tools/capture.py`` and replay it through the real mouse controller.

    python tools/analyze_capture.py                       # latest capture
    python tools/analyze_capture.py path/to/capture.npz

Reports, per phase: tracking quality, landmark jitter, pinch distances, the clicks the controller would have sent,
and how the cursor filter and pinch thresholds trade steadiness against lag and false clicks.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from gestura.application.mouse_control import ControlState, MouseController, map_to_region
from gestura.core.paths import data_dir
from gestura.core.settings import ControlSettings
from gestura.domain.filters import OneEuroFilter
from gestura.domain.geometry import hand_features
from gestura.domain.gestures import RulePoseClassifier
from gestura.domain.hand import Hand, Handedness, Landmark, TrackingResult
from gestura.domain.ports import MouseButton

READY = -1
SMOOTH_WINDOW = 9  # frames (0.3 s at 30 fps) for the drift-free reference signal
STILL_PHASES = ("open_palm", "point_still")
NO_CLICK_PHASES = ("open_palm", "point_still", "point_move", "natural")


@dataclass(frozen=True)
class Capture:
    t_ms: np.ndarray
    phase: np.ndarray
    n_hands: np.ndarray
    handedness: np.ndarray
    score: np.ndarray
    image: np.ndarray  # (N, 21, 3), NaN when no hand
    world: np.ndarray
    meta: dict[str, Any]

    @property
    def phase_names(self) -> list[str]:
        return [p["name"] for p in self.meta["phases"]]

    def mask(self, name: str) -> np.ndarray:
        return np.asarray(self.phase == self.phase_names.index(name), dtype=bool)

    def found(self) -> np.ndarray:
        return ~np.isnan(self.image[:, 0, 0])

    def control(self) -> ControlSettings:
        raw = dict(self.meta["settings"]["control"])
        raw["dominant_hand"] = Handedness(raw["dominant_hand"])
        return ControlSettings(**raw)

    def hands(self) -> list[Hand | None]:
        return [
            Hand(self.image[i], self.world[i], Handedness(self.handedness[i]), float(self.score[i])) if found else None
            for i, found in enumerate(self.found())
        ]


def load(path: Path) -> Capture:
    with np.load(path) as z:
        arrays = {k: z[k] for k in z.files}
    meta = json.loads(str(arrays.pop("meta")))
    return Capture(meta=meta, **arrays)


def latest_capture() -> Path:
    files = sorted((data_dir() / "captures").glob("capture-*.npz"))
    if not files:
        raise SystemExit("No capture found. Record one with: python tools/capture.py")
    return files[-1]


# ---------------------------------------------------------------------------------------------------- measures
def centered_mean(x: np.ndarray, window: int = SMOOTH_WINDOW) -> np.ndarray:
    """Non-causal moving average (no lag): the 'intended' position, with landmark noise removed."""
    kernel = np.ones(window) / window
    pad = window // 2
    padded = np.pad(x, ((pad, pad), (0, 0)), mode="edge")
    return np.stack([np.convolve(padded[:, j], kernel, mode="valid") for j in range(x.shape[1])], axis=1)


def percentiles(values: np.ndarray) -> str:
    return "/".join(f"{v:.2f}" for v in np.percentile(values, (5, 50, 95))) if len(values) else "-"


def rms(error: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.sum(error**2, axis=1)))) if len(error) else float("nan")


def jitter(points: np.ndarray) -> float:
    """RMS distance between the signal and its own smoothed version (same units as ``points``)."""
    return rms(points - centered_mean(points))


class Recorder:
    def __init__(self) -> None:
        self.frame = 0
        self.moves: dict[int, tuple[float, float]] = {}
        self.presses: list[tuple[int, MouseButton]] = []

    def move_to(self, x: float, y: float) -> None:
        self.moves[self.frame] = (x, y)

    def press(self, button: MouseButton) -> None:
        self.presses.append((self.frame, button))

    def release(self, button: MouseButton) -> None:
        pass


@dataclass(frozen=True)
class Replay:
    presses: list[tuple[int, MouseButton]]
    cursor: dict[int, tuple[float, float]]
    states: list[ControlState]


def replay(cap: Capture, settings: ControlSettings, hands: list[Hand | None]) -> Replay:
    settings = dataclasses.replace(settings, enabled_on_start=True)
    pointer = Recorder()
    ctrl = MouseController(
        settings, pointer, RulePoseClassifier(), mirrored=bool(cap.meta["settings"]["camera"]["mirror"])
    )
    states = []
    for i, hand in enumerate(hands):
        pointer.frame = i
        states.append(ctrl.update(TrackingResult(int(cap.t_ms[i]), (hand,) if hand else (), 0.0)).state)
    return Replay(pointer.presses, pointer.moves, states)


def presses_in(r: Replay, mask: np.ndarray, button: MouseButton) -> int:
    return sum(1 for frame, b in r.presses if b is button and mask[frame])


# ----------------------------------------------------------------------------------------------------- report
def table(headers: Iterable[str], rows: Iterable[Iterable[object]]) -> str:
    cells = [[str(h) for h in headers], *[[f"{c:.2f}" if isinstance(c, float) else str(c) for c in r] for r in rows]]
    widths = [max(len(row[i]) for row in cells) for i in range(len(cells[0]))]
    lines = ["  ".join(c.rjust(w) for c, w in zip(row, widths, strict=True)) for row in cells]
    return "\n".join([lines[0], "  ".join("-" * w for w in widths), *lines[1:]])


def report(cap: Capture) -> None:  # noqa: PLR0915 - a linear report, clearer in one place
    s = cap.control()
    fw, fh = cap.meta["frame_size"]
    sw, sh = cap.meta["screen_size"]
    gain = np.array([sw / ((s.region_right - s.region_left) * fw), sh / ((s.region_bottom - s.region_top) * fh)])
    found = cap.found()
    hands = cap.hands()
    feats = [hand_features(h) if h else None for h in hands]
    seconds = (cap.t_ms[-1] - cap.t_ms[0]) / 1000
    print(
        f"Capture: {len(cap.t_ms)} frames in {seconds:.0f} s ({len(cap.t_ms) / seconds:.1f} fps), "
        f"camera {fw}x{fh}, screen {sw}x{sh}, cursor gain {gain[0]:.1f} x {gain[1]:.1f} screen px per camera px"
    )
    print(f"Dominant hand setting: {s.dominant_hand}\n")

    print("== Tracking per phase ==")
    rows: list[tuple[object, ...]] = []
    for name in cap.phase_names:
        m = cap.mask(name)
        labels = cap.handedness[m & found]
        dominant = float(np.mean(labels == str(s.dominant_hand))) if len(labels) else 0.0
        rows.append((name, int(m.sum()), f"{found[m].mean():.0%}", f"{dominant:.0%}", float(np.nanmean(cap.score[m]))))
    print(table(("phase", "frames", "hand found", f"labelled {s.dominant_hand}", "score"), rows), "\n")

    print("== Landmark jitter while holding still (RMS, camera px -> screen px) ==")
    rows.clear()
    for name in STILL_PHASES:
        m = cap.mask(name) & found
        for lm in (Landmark.INDEX_TIP, Landmark.INDEX_MCP, Landmark.WRIST):
            px = jitter(cap.image[m][:, lm, :2] * (fw, fh))
            rows.append((name, lm.name, px, px * float(gain.mean())))
    print(table(("phase", "landmark", "camera px", "screen px"), rows), "\n")

    print("== Pinch distances (palm lengths): 5th / 50th / 95th percentile ==")
    rows.clear()
    for name in cap.phase_names:
        m = cap.mask(name)
        pi = np.array([f.pinch_index for f, ok in zip(feats, m, strict=True) if ok and f])
        pm = np.array([f.pinch_middle for f, ok in zip(feats, m, strict=True) if ok and f])
        rows.append((name, percentiles(pi), percentiles(pm)))
    print(table(("phase", "thumb-index", "thumb-middle"), rows), "\n")

    current = replay(cap, s, hands)
    print(
        f"== Replay with current settings (pinch_on {s.pinch_on}, pinch_off {s.pinch_off}, "
        f"filter {s.smoothing_min_cutoff}/{s.smoothing_beta}) =="
    )
    rows.clear()
    for name in cap.phase_names:
        m = cap.mask(name)
        armed = np.mean([st is ControlState.ARMED for st, ok in zip(current.states, m, strict=True) if ok])
        frames = [int(i) for i in np.flatnonzero(m) if int(i) in current.cursor]
        pts = np.array([current.cursor[i] for i in frames]) * (sw, sh) if frames else np.empty((0, 2))
        cursor_jitter = jitter(pts) if len(pts) > SMOOTH_WINDOW else float("nan")
        rows.append(
            (
                name,
                f"{armed:.0%}",
                presses_in(current, m, MouseButton.LEFT),
                presses_in(current, m, MouseButton.RIGHT),
                cursor_jitter,
            )
        )
    print(table(("phase", "armed", "left presses", "right presses", "cursor jitter px"), rows))
    print(
        "Expected: no presses in open_palm/point_still/point_move/natural; ~1 left press per second in "
        "pinch_index, ~1 right press per second in pinch_middle.\n"
    )

    print("== Pinch thresholds: wanted presses vs unwanted presses ==")
    no_click = np.logical_or.reduce([cap.mask(n) for n in NO_CLICK_PHASES])
    rows.clear()
    for on in (0.15, 0.20, 0.25, 0.30):
        for gap in (0.10, 0.15):
            trial = dataclasses.replace(s, pinch_on=on, pinch_off=on + gap, pinch_guard=max(s.pinch_guard, on + gap))
            r = replay(cap, trial, hands)
            rows.append(
                (
                    on,
                    on + gap,
                    presses_in(r, cap.mask("pinch_index"), MouseButton.LEFT),
                    presses_in(r, cap.mask("pinch_index"), MouseButton.RIGHT),
                    presses_in(r, cap.mask("pinch_middle"), MouseButton.RIGHT),
                    presses_in(r, cap.mask("pinch_middle"), MouseButton.LEFT),
                    presses_in(r, no_click, MouseButton.LEFT) + presses_in(r, no_click, MouseButton.RIGHT),
                )
            )
    print(table(("on", "off", "L in L-phase", "R in L-phase", "R in R-phase", "L in R-phase", "any in no-click"), rows))
    print()

    print("== Cursor filter: shaking while still vs error while moving (screen px RMS, lower is better) ==")
    still = cap.mask("point_still") & found
    moving = cap.mask("point_move") & found
    raw = {}
    for name, m in (("still", still), ("moving", moving)):
        idx = np.flatnonzero(m)
        tip = cap.image[idx][:, Landmark.INDEX_TIP, :2]
        raw[name] = (idx, np.array([map_to_region(float(x), float(y), s) for x, y in tip]))
    rows.clear()
    for min_cutoff in (0.3, 0.5, 1.0, 2.0):
        for beta in (0.5, 2.0, 5.0, 10.0):
            errors = []
            for name in ("still", "moving"):
                idx, target = raw[name]
                fx, fy = OneEuroFilter(min_cutoff, beta), OneEuroFilter(min_cutoff, beta)
                t = cap.t_ms[idx] / 1000
                out = np.array([(fx(x, ti), fy(y, ti)) for (x, y), ti in zip(target, t, strict=True)]) * (sw, sh)
                # Still: the cursor's own shaking. Moving: distance to where the hand really was (lag + shaking).
                errors.append(jitter(out) if name == "still" else rms(out - centered_mean(target) * (sw, sh)))
            rows.append((min_cutoff, beta, *errors))
    print(table(("min_cutoff", "beta", "still px", "moving px"), rows))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, nargs="?")
    args = parser.parse_args()
    report(load(args.path or latest_capture()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
