"""The dataset builder (tools/build_dataset.py) on synthetic recordings."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from build_dataset import (
    MOTION_CLASSES,
    POSE_CLASSES,
    Samples,
    Source,
    build,
    load_manifest,
    motion_samples,
    swipe_extent,
)

from gestura.domain.features import MOTION_SECONDS, MOTION_STEPS, POSE_SIZE
from gestura.domain.hand import Handedness, TrackingResult
from gestura.infrastructure.recordings import LabelKind, Recording, RecordingWriter, Segment
from handmaker import FIST, OPEN, make_hand

FRAME_MS = 33
MOTION, POSE = LabelKind.MOTION, LabelKind.POSE
SEGMENTS = (
    Segment("fist/move", "fist", POSE, 2.0, "fist"),
    Segment("swipe_right/idle1", "idle", MOTION, 1.0, "hold still"),
    Segment("swipe_right/1", "swipe_right", MOTION, 2.0, "swipe right"),
)
# The swipe segment: still for 0.4 s, 0.3 image widths to the right in 0.3 s, still, back from 1.0 s.
SWIPE_START, SWIPE_END, RETURN_START, RETURN_END = 0.4, 0.7, 1.0, 1.4


def _swipe_x(s: float, distance: float) -> float:
    if s < SWIPE_START:
        return 0.3
    if s < SWIPE_END:
        return 0.3 + distance * (s - SWIPE_START) / (SWIPE_END - SWIPE_START)
    if s < RETURN_START:
        return 0.3 + distance
    return 0.3 + distance * max(0.0, 1 - (s - RETURN_START) / (RETURN_END - RETURN_START))


def _record(path: Path, *, distance: float = 0.3, participant: str = "T1") -> Recording:
    writer = RecordingWriter(SEGMENTS, Handedness.RIGHT)
    t = 0
    for index, segment in enumerate(SEGMENTS):
        for k in range(round(segment.seconds * 1000 / FRAME_MS)):
            s = k * FRAME_MS / 1000
            if segment.kind is POSE:
                hand = make_hand(extended=FIST, image_xy=(0.4 + 0.05 * s, 0.5))
            else:
                x = _swipe_x(s, distance) if segment.label == "swipe_right" else 0.3
                hand = make_hand(extended=OPEN, image_xy=(x, 0.5))
            writer.add(TrackingResult(t, (hand,), 5.0), index)
            t += FRAME_MS
    settings = {"camera": {"mirror": True}, "control": {"dominant_hand": "Right"}}
    writer.save(path, {"participant": participant, "frame_size": (640, 480), "settings": settings})
    return Recording.load(path)


def test_swipe_extent_finds_the_swipe_and_the_return(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    extent = swipe_extent(rec, 2)
    assert extent is not None
    start = rec.t_ms[rec.segment == 2][0]
    onset, done, back = (v - start for v in extent)
    assert SWIPE_START * 1000 <= onset <= (SWIPE_START + 0.1) * 1000
    assert (SWIPE_END - 0.1) * 1000 <= done <= SWIPE_END * 1000
    assert RETURN_START * 1000 <= back <= (RETURN_START + 0.1) * 1000


def test_swipe_windows_hold_the_swipe_and_not_the_return(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    out = Samples()
    assert motion_samples(rec, "T1", frozenset({MOTION}), out) == []
    swipes = [x for x, y in zip(out.x, out.y, strict=True) if MOTION_CLASSES[y] == "swipe_right"]
    assert len(swipes) >= 3
    for window in swipes:
        wrist_x = window[:, 0]
        assert wrist_x[-1] - wrist_x[0] > 0.5  # the whole swipe, in palm lengths
        swipe = wrist_x.max() - wrist_x[0]
        assert wrist_x[-1] >= wrist_x.max() - 0.1 * swipe  # at most 10% of the way back
    groups = {g for g, y in zip(out.group, out.y, strict=True) if MOTION_CLASSES[y] == "none"}
    assert groups == {"T1/swipe_right/idle1"}  # pose segments are not used for motion here


def test_none_windows_stay_inside_their_segment(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    out = Samples()
    motion_samples(rec, "T1", frozenset({POSE}), out)
    assert set(out.group) == {"T1/fist/move"}
    assert set(out.y) == {MOTION_CLASSES.index("none")}
    expected = int((SEGMENTS[0].seconds - MOTION_SECONDS) / 0.1) + 1
    assert abs(len(out.x) - expected) <= 1


def test_a_swipe_that_hardly_moves_is_left_out(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz", distance=0.03)
    out = Samples()
    dropped = motion_samples(rec, "T1", frozenset({MOTION}), out)
    assert len(dropped) == 1
    assert dropped[0].startswith("T1/swipe_right/1: moved less")
    assert "swipe_right" not in {MOTION_CLASSES[y] for y in out.y}


def test_build_writes_the_dataset(tmp_path: Path) -> None:
    _record(tmp_path / "a.npz", participant="T1")
    _record(tmp_path / "b.npz", participant="T2")
    sources = [Source("a.npz", frozenset({POSE})), Source("b.npz", frozenset({MOTION}))]
    meta = build(sources, tmp_path, tmp_path / "out" / "ds.npz")
    with np.load(tmp_path / "out" / "ds.npz") as z:
        assert z["pose_x"].shape[1:] == (POSE_SIZE,)
        assert z["motion_x"].shape[1:] == (MOTION_STEPS, POSE_SIZE)
        assert set(z["pose_y"]) == {POSE_CLASSES.index("fist")}
        assert {g.split("/")[0] for g in z["pose_group"]} == {"T1"}
        assert {g.split("/")[0] for g in z["motion_group"] if not g.endswith("fist/move")} == {"T2"}
        assert json.loads(str(z["meta"]))["sources"] == meta["sources"]
    assert [s["participant"] for s in meta["sources"]] == ["T1", "T2"]  # type: ignore[attr-defined]


def test_manifest(tmp_path: Path) -> None:
    path = tmp_path / "m.toml"
    path.write_text('[[recording]]\nfile = "a.npz"\nuse = ["pose", "motion"]\nnote = "x"\n', encoding="utf-8")
    assert load_manifest(path) == [Source("a.npz", frozenset({POSE, MOTION}), "x")]
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="no recording"):
        load_manifest(path)
