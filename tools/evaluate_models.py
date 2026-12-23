"""Replays the [[test]] recordings of dataset/recordings.toml through the trained models, the way the app runs them.

    python tools/evaluate_models.py                      # models from %LOCALAPPDATA%/Gestura/models
    python tools/evaluate_models.py --models D:/Downloads --json report.json

Test recordings are never trained on, so these numbers say how the models do on data they haven't seen:
- pose: share of frames whose pose is named right, per segment and per class, next to today's hand-written rules
  for the poses they know;
- motion: cued swipes found with the right direction, missed, or with a wrong extra direction, and swipes found
  where none was asked (in idle, between steps, ...). As in the app, a swipe counts only if the hand held a swipe
  pose (index up: point, middle or index pinch) just before it (--gate none turns that off, to compare). The hand
  held still before each pointing swipe is scored as a pose of its own, "held to swipe": right when the pose model
  names one of the gate's poses there;
- natural: swipes found per minute during normal hand use, where every one is a false alarm.

Then, over all test recordings together, the project's bar (--target, 95%): every pose named right in that share
of its frames, that share of cued swipes found, and that share of detected swipes being ones that were asked for.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from build_dataset import MANIFEST, held_before_swipe, in_view, is_skipped, pose_label, swipe_extents
from record_gestures import ROW_SUFFIX

from gestura.application.gesture_recognition import (
    OPPOSITE_MS,
    SETTLE_MS,
    SWIPE_POSES,
    SWIPE_THRESHOLD,
    PoseGate,
    PoseRecognizer,
    Recognition,
    SwipeDetector,
)
from gestura.application.swipes import StrokeSwipeDetector
from gestura.core.paths import data_dir
from gestura.domain.geometry import hand_features
from gestura.domain.gestures import Pose, RulePoseClassifier
from gestura.infrastructure.gesture_model import GestureModel, ModelError
from gestura.infrastructure.recordings import DISCARDED, NO_SEGMENT, Recording

KINDS = ("pose", "motion", "natural")
_RULE_NAMES = {Pose.OPEN_PALM: "open_palm", Pose.FIST: "fist", Pose.POINT: "point"}
_LATE_MS = 300  # a swipe found this soon after its segment ended still belongs to it
TARGET = 0.95  # the project's bar for every check (team decision, 2026-12-06)


@dataclass(frozen=True, slots=True)
class TestRecording:
    file: str
    use: frozenset[str]
    note: str = ""
    skip: frozenset[str] = frozenset()  # segment name patterns known to be held wrongly


def load_tests(path: Path = MANIFEST) -> list[TestRecording]:
    entries = tomllib.loads(path.read_text(encoding="utf-8")).get("test", [])
    tests = [
        TestRecording(e["file"], frozenset(e["use"]), e.get("note", ""), frozenset(e.get("skip", ()))) for e in entries
    ]
    for t in tests:
        if not t.use <= set(KINDS):
            raise ValueError(f"{t.file}: unknown use {sorted(t.use - set(KINDS))}, expected some of {KINDS}")
    return tests


# --------------------------------------------------------------------------------------------------- poses
HELD = "held to swipe"  # the hand held still before a pointing swipe, as a class of the pose report


def evaluate_poses(
    rec: Recording,
    recognizer: PoseRecognizer,
    skip: frozenset[str] = frozenset(),
    held_poses: frozenset[str] = frozenset(SWIPE_POSES),
) -> dict[str, Any]:
    """``held_poses``: the poses that are right for the hand held before a pointing swipe (the gate's)."""
    hands = rec.hands()
    rules = RulePoseClassifier()
    per_segment: dict[str, dict[str, Any]] = {}
    per_class: dict[str, list[bool]] = defaultdict(list)
    model_vs_rules: dict[str, dict[str, list[bool]]] = defaultdict(lambda: {"model": [], "rules": []})
    for i, seg in enumerate(rec.segments):
        label = pose_label(rec, i)
        if label is None or is_skipped(seg.name, skip):
            continue
        accepted = {label}
        if held_before_swipe(rec, i):
            label, accepted = HELD, set(held_poses)
        found = [h for k in np.flatnonzero(rec.segment == i) if (h := hands[k]) is not None]
        names = [r.label for r in recognizer.recognize_all(found)]
        right = [n in accepted for n in names]
        mistakes = Counter(n for n in names if n not in accepted).most_common(2)
        per_segment[seg.name] = {
            "frames": len(right),
            "right": float(np.mean(right)) if right else 0.0,
            "mistakes": mistakes,
        }
        per_class[label] += right
        if label in _RULE_NAMES.values():
            model_vs_rules[label]["model"] += right
            model_vs_rules[label]["rules"] += [
                _RULE_NAMES.get(rules.classify(h, hand_features(h))) == label for h in found
            ]
    every = [r for v in per_class.values() for r in v]
    return {
        "right": float(np.mean(every)) if every else 0.0,
        "per_class": {c: float(np.mean(v)) for c, v in per_class.items()},
        "per_class_frames": {c: [sum(v), len(v)] for c, v in per_class.items()},  # [right, all]
        "per_segment": per_segment,
        "model_vs_rules": {c: {k: float(np.mean(v)) for k, v in d.items()} for c, d in model_vs_rules.items()},
    }


def print_poses(r: dict[str, Any]) -> None:
    print(f"  {'segment':28s} right  most common mistakes")
    for name, s in r["per_segment"].items():
        mistakes = ", ".join(f"{label} {n}" for label, n in s["mistakes"])
        print(f"  {name:28s} {s['right']:5.0%}  {mistakes}")
    print(f"  all pose frames: {r['right']:.1%} named right")
    print("  " + ", ".join(f"{c} {v:.0%}" for c, v in r["per_class"].items()))
    for c, d in r["model_vs_rules"].items():
        print(f"  {c}: model {d['model']:.0%}, hand-written rules {d['rules']:.0%}")


# -------------------------------------------------------------------------------------------------- swipes
def detect(rec: Recording, detector: SwipeDetector | StrokeSwipeDetector) -> list[tuple[int, Recognition]]:
    detector.reset()
    found = []
    for t, hand in zip(rec.t_ms, rec.hands(), strict=True):
        if (r := detector.update(int(t), hand)) is not None:
            found.append((r.seen_ms if r.seen_ms is not None else int(t), r))  # a held swipe belongs where it was made
    return found


def _where(rec: Recording, t: int) -> str:
    k = min(int(np.searchsorted(rec.t_ms, t)), len(rec.t_ms) - 1)
    s = int(rec.segment[k])
    if s == NO_SEGMENT:
        return "between steps"
    if s == DISCARDED:
        return "a dropped attempt"
    seg = rec.segments[s]
    return seg.label if seg.label in ("idle", "no_swipe") else f"{seg.kind.value} segment"


def _in_segment(rec: Recording, i: int, t: int) -> bool:
    times = rec.t_ms[rec.segment == i]
    return len(times) > 0 and times[0] <= t <= times[-1] + _LATE_MS


def _after_row_its_way(rec: Recording, t: int, label: str) -> bool:
    """Is ``t`` in the pause right after a row of swipes, and ``label`` the row's direction? People keep swiping after
    the row's time is up (docs/DIFFICULTIES.md, 2026-12-07), so such a swipe was most likely made."""
    k = int(np.clip(np.searchsorted(rec.t_ms, t), 0, len(rec.t_ms) - 1))
    if rec.segment[k] != NO_SEGMENT:
        return False
    before = rec.segment[:k][rec.segment[:k] != NO_SEGMENT]
    if not len(before) or before[-1] < 0:
        return False
    seg = rec.segments[int(before[-1])]
    return seg.name.endswith(ROW_SUFFIX) and seg.label == label


def evaluate_motion(
    rec: Recording, found: list[tuple[int, Recognition]], skip: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """Cued swipes found, missed or joined by another direction, and swipes found where none was asked.

    Swipes inside attempts dropped with R, or inside skipped segments, are not scored: what was meant there is
    unknown (measured: the swipes found in dropped attempts went the way of the step being redone). Nor are swipes
    in the pause right after a row that go the row's way: the hand was often still swiping (team decision).
    """
    skipped = [i for i, s in enumerate(rec.segments) if is_skipped(s.name, skip)]
    k = np.clip(np.searchsorted(rec.t_ms, [t for t, _ in found]), 0, len(rec.t_ms) - 1)
    unscored = {
        t
        for (t, _), j in zip(found, k, strict=True)
        if rec.segment[j] == DISCARDED or any(_in_segment(rec, i, t) for i in skipped)
    }
    after_rows = {t for t, r in found if t not in unscored and _after_row_its_way(rec, t, r.label)}
    used_by_rows = {t for t, _ in found if any(_in_segment(rec, i, t) for i, s in enumerate(rec.segments))}
    unscored |= after_rows - used_by_rows  # one found within _LATE_MS of the row's end still belongs to the row
    found = [(t, r) for t, r in found if t not in unscored]
    # a session stopped early lists steps it never reached: they hold no frames and nothing was asked there
    recorded = set(np.unique(rec.segment).tolist())
    cued = [
        (i, s)
        for i, s in enumerate(rec.segments)
        if s.label.startswith("swipe_") and i not in skipped and i in recorded
    ]
    hits, asked, missed, wrong = 0, 0, [], []
    used: set[int] = set()
    extra: Counter[str] = Counter()
    for i, seg in cued:
        times = rec.t_ms[rec.segment == i]
        inside = [(t, r) for t, r in found if times[0] <= t <= times[-1] + _LATE_MS]
        used.update(t for t, _ in inside)
        right = sum(r.label == seg.label for _, r in inside)
        # a row holds as many swipes as the hand made in view, measured as the dataset builder does; others hold one
        row = seg.name.endswith(ROW_SUFFIX)
        expected = sum(in_view(rec, done) for _, done, _ in swipe_extents(rec, i)) if row else 1
        asked += expected
        hits += min(right, expected)
        if right < expected:
            missed.append(seg.name if expected == 1 else f"{seg.name} ({expected - right} of {expected})")
        if right > expected:
            extra["a row, more swipes than made"] += right - expected
        wrong += [f"{seg.name}: {r.label}" for _, r in inside if r.label != seg.label]
    extra.update(_where(rec, t) for t, _ in found if t not in used)
    return {
        "cued": asked,
        "found": hits,
        "detected": len(found),
        "missed": missed,
        "wrong_direction": wrong,
        "unasked": dict(extra),
        "not_scored": len(unscored),
        "after_rows": len(after_rows - used_by_rows),
    }


def evaluate_natural(rec: Recording, found: list[tuple[int, Recognition]]) -> dict[str, Any]:
    minutes = float(rec.t_ms[-1] - rec.t_ms[0]) / 60000
    return {"minutes": minutes, "swipes": len(found), "per_minute": len(found) / minutes if minutes else 0.0}


# -------------------------------------------------------------------------------------------------- target
def against_target(tests: dict[str, dict[str, Any]], target: float) -> dict[str, Any]:
    """The project's bar, over every test recording together: each pose, cued swipes found, detected swipes real."""
    right: Counter[str] = Counter()
    frames: Counter[str] = Counter()
    for r in tests.values():
        for label, (ok, n) in r.get("pose", {}).get("per_class_frames", {}).items():
            right[label] += ok
            frames[label] += n
    motion = [r["motion"] for r in tests.values() if "motion" in r]
    hits, cued = sum(m["found"] for m in motion), sum(m["cued"] for m in motion)
    detected = sum(m["detected"] for m in motion) + sum(
        r["natural"]["swipes"] for r in tests.values() if "natural" in r
    )
    checks: dict[str, dict[str, Any]] = {}
    if frames:
        weakest = min(frames, key=lambda c: right[c] / frames[c])
        checks["each pose named right"] = {"value": right[weakest] / frames[weakest], "detail": f"weakest: {weakest}"}
    if cued:
        checks["cued swipes found"] = {"value": hits / cued, "detail": f"{hits}/{cued}"}
    if detected:
        checks["detected swipes that were asked for"] = {"value": hits / detected, "detail": f"{hits}/{detected}"}
    for check in checks.values():
        check["pass"] = check["value"] >= target
    return {"target": target, "checks": checks, "pass": bool(checks) and all(c["pass"] for c in checks.values())}


def print_target(result: dict[str, Any]) -> None:
    print(f"\nTarget: {result['target']:.0%} on recordings never trained on")
    for name, c in result["checks"].items():
        print(f"  {name:38s} {c['value']:6.1%}  {'pass' if c['pass'] else 'FAIL'}  ({c['detail']})")
    print(f"  {'reached' if result['pass'] else 'not reached yet'}")


# ---------------------------------------------------------------------------------------------------- main
def evaluate(
    tests: list[TestRecording],
    data: Path,
    models: Path,
    *,
    threshold: float,
    cooldown_ms: float,
    opposite_ms: float = OPPOSITE_MS,
    gate: tuple[str, ...] | None = SWIPE_POSES,
    gate_confidence: float = 0.0,
    gate_hold_ms: float = 300.0,
    gate_still: float | None = None,
    gate_keep_ms: float = 0.0,
    settle_ms: float = 0.0,
    target: float = TARGET,
    rule: str = "model",
) -> dict[str, Any]:
    """``rule``: "stroke" is the app's (``gestura.application.swipes``), which has no use for the threshold, cooldown,
    opposite and settle values; "model" is the first one, which they describe.
    ``gate``: the poses, one of which held before a swipe makes it count (None: any), named at ``gate_confidence``
    or more, for ``gate_hold_ms``, still (``gate_still``) if given; the gate stays open ``gate_keep_ms`` after a swipe
    (``PoseGate``). ``settle_ms``: a swipe is held that long to catch a wind-up (``SwipeDetector``); a held swipe is
    scored where its movement was made. The hand held before pointing swipes is scored right when named one of them
    (``SWIPE_POSES`` without a gate)."""
    pose_model = GestureModel.load(models / "gestura_pose.npz")
    motion_model = GestureModel.load(models / "gestura_motion.npz")
    for model in (pose_model, motion_model):  # a model trained on an older dataset than meant was caught here once
        print(
            f"{model.name}: trained {model.meta.get('created')} on {model.meta.get('dataset')},",
            f"{model.members} network(s)",
        )
    report: dict[str, Any] = {
        "models": {
            m.name: {"created": m.meta.get("created"), "dataset": m.meta.get("dataset"), "networks": m.members}
            for m in (pose_model, motion_model)
        },
        "swipe_rule": {
            "rule": rule,
            "threshold": threshold,
            "cooldown_ms": cooldown_ms,
            "opposite_ms": opposite_ms,
            "gate": list(gate) if gate is not None else None,
            "gate_confidence": gate_confidence,
            "gate_hold_ms": gate_hold_ms,
            "gate_still": gate_still,
            "gate_keep_ms": gate_keep_ms,
            "settle_ms": settle_ms,
        },
        "tests": {},
    }
    natural_swipes, natural_minutes = 0, 0.0
    for test in tests:
        rec = Recording.load(data / test.file)
        result: dict[str, Any] = {"note": test.note, "skipped": sorted(test.skip)}
        print(f"\n=== {test.file} ({', '.join(sorted(test.use))}) {test.note}")
        if test.skip:
            print(f"  skipped: {', '.join(sorted(test.skip))}")
        if "pose" in test.use:
            result["pose"] = evaluate_poses(
                rec, PoseRecognizer(pose_model, mirrored=rec.mirrored), test.skip, frozenset(gate or SWIPE_POSES)
            )
            print_poses(result["pose"])
        if test.use & {"motion", "natural"}:
            pose_gate = (
                None
                if gate is None
                else PoseGate(
                    PoseRecognizer(pose_model, mirrored=rec.mirrored),
                    gate,
                    confidence=gate_confidence,
                    hold_ms=gate_hold_ms,
                    still=gate_still,
                    keep_ms=gate_keep_ms,
                )
            )
            detector: SwipeDetector | StrokeSwipeDetector
            if rule == "stroke":
                detector = StrokeSwipeDetector(motion_model, mirrored=rec.mirrored, gate=pose_gate)
            else:
                detector = SwipeDetector(
                    motion_model,
                    mirrored=rec.mirrored,
                    threshold=threshold,
                    cooldown_ms=cooldown_ms,
                    opposite_ms=opposite_ms,
                    settle_ms=settle_ms,
                    gate=pose_gate,
                )
            found = detect(rec, detector)
            if "motion" in test.use:
                m = result["motion"] = evaluate_motion(rec, found, test.skip)
                print(f"  cued swipes found: {m['found']}/{m['cued']}; missed: {', '.join(m['missed']) or 'none'}")
                print(f"  wrong extra direction: {', '.join(m['wrong_direction']) or 'none'}")
                unasked = ", ".join(f"{n} in {w}" for w, n in m["unasked"].items()) or "none"
                print(f"  swipes nobody asked for: {sum(m['unasked'].values())} ({unasked})")
                if m["not_scored"]:
                    print(
                        f"  not scored (in dropped attempts, skipped steps, or right after a row its way): "
                        f"{m['not_scored']}, {m['after_rows']} of them after a row"
                    )
            if "natural" in test.use:
                n = result["natural"] = evaluate_natural(rec, found)
                natural_swipes += n["swipes"]
                natural_minutes += n["minutes"]
                print(f"  swipes during normal use: {n['swipes']} in {n['minutes']:.1f} min")
        report["tests"][test.file] = result
    if natural_minutes:
        report["natural_per_minute"] = natural_swipes / natural_minutes
        print(
            f"\nFalse swipes during normal use: {natural_swipes} in {natural_minutes:.1f} min "
            f"({report['natural_per_minute']:.1f} per minute)"
        )
    report["target"] = against_target(report["tests"], target)
    print_target(report["target"])
    return report


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", type=Path, default=data_dir() / "models", help="folder with gestura_*.npz")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--data", type=Path, default=data_dir(), help="folder the manifest paths are relative to")
    parser.add_argument(
        "--rule", choices=("stroke", "model"), default="stroke", help="stroke: the app's; model: the first one"
    )
    parser.add_argument("--threshold", type=float, default=SWIPE_THRESHOLD, help="swipe probability needed")
    parser.add_argument("--cooldown", type=float, default=800.0, help="ms after a swipe before the next one")
    parser.add_argument("--opposite", type=float, default=OPPOSITE_MS, help="ms after a swipe its opposite is ignored")
    parser.add_argument(
        "--settle", type=float, default=0.0, help=f"ms a swipe is held to catch a wind-up (candidate: {SETTLE_MS:g})"
    )
    parser.add_argument(
        "--gate",
        default=",".join(SWIPE_POSES),
        help="poses (comma-separated), one of which held before a swipe makes it count; 'none': any",
    )
    parser.add_argument("--gate-confidence", type=float, default=0.0, help="pose probability the gate needs")
    parser.add_argument("--gate-hold", type=float, default=300.0, help="ms the gate's pose must be held")
    parser.add_argument("--gate-still", type=float, help="the hand still while held: knuckle box, image fraction")
    parser.add_argument("--gate-keep", type=float, default=0.0, help="ms the gate stays open after a swipe")
    parser.add_argument("--target", type=float, default=TARGET, help="share each check must reach")
    parser.add_argument("--json", type=Path, help="also write the full report here")
    args = parser.parse_args()
    try:
        tests = load_tests(args.manifest)
        report = evaluate(
            tests,
            args.data,
            args.models,
            threshold=args.threshold,
            cooldown_ms=args.cooldown,
            opposite_ms=args.opposite,
            gate=None if args.gate == "none" else tuple(p.strip() for p in args.gate.split(",") if p.strip()),
            gate_confidence=args.gate_confidence,
            gate_hold_ms=args.gate_hold,
            gate_still=args.gate_still,
            gate_keep_ms=args.gate_keep,
            settle_ms=args.settle,
            target=args.target,
            rule=args.rule,
        )
    except (OSError, ValueError, KeyError, ModelError) as exc:
        print(f"Could not evaluate: {exc}")
        return 1
    if args.json:
        args.json.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Report written to {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
