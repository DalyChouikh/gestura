"""The bookkeeping of tools/evaluate_models.py: which swipes count as found, missed, or not asked for."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from evaluate_models import HELD, against_target, evaluate_motion, evaluate_natural, evaluate_poses, load_tests

from gestura.application.gesture_recognition import PoseRecognizer, Recognition
from gestura.domain.hand import Handedness, TrackingResult
from gestura.infrastructure.recordings import DISCARDED, LabelKind, Recording, RecordingWriter, Segment
from test_build_dataset import PAUSE_S, ROW_SWIPES, _record, _record_row
from test_gesture_recognition import _PoseModel


def _time_in(rec: Recording, segment: int, offset_ms: int = 500) -> int:
    return int(rec.t_ms[rec.segment == segment][0]) + offset_ms


def test_swipes_are_sorted_into_found_wrong_and_unasked(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")  # segments: 0 fist/move, 1 swipe_right/idle1, 2 swipe_right/1
    found = [
        (_time_in(rec, 2), Recognition("swipe_right", 0.99)),
        (_time_in(rec, 2, 1500), Recognition("swipe_left", 0.95)),  # the hand coming back
        (_time_in(rec, 1), Recognition("swipe_up", 0.92)),
        (int(rec.t_ms[0]) + 1000, Recognition("swipe_left", 0.91)),  # in the pause before the first segment
    ]
    result = evaluate_motion(rec, found)
    assert result["cued"] == 1
    assert result["found"] == 1
    assert result["missed"] == []
    assert result["wrong_direction"] == ["swipe_right/1: swipe_left"]
    assert result["unasked"] == {"idle": 1, "between steps": 1}


def test_a_missed_swipe(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    result = evaluate_motion(rec, [(_time_in(rec, 2), Recognition("swipe_up", 0.99))])
    assert result["found"] == 0
    assert result["missed"] == ["swipe_right/1"]


def test_steps_a_stopped_session_never_reached_are_not_asked(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    writer = RecordingWriter(
        (*rec.segments, Segment("swipe_left/1", "swipe_left", LabelKind.MOTION, 2.0, "")), Handedness.RIGHT
    )
    hands = rec.hands()
    for k, t in enumerate(rec.t_ms):  # the same frames, the last step listed but never recorded
        writer.add(TrackingResult(int(t), (hands[k],) if hands[k] is not None else (), 5.0), int(rec.segment[k]))
    writer.save(tmp_path / "stopped.npz", rec.meta)
    stopped = Recording.load(tmp_path / "stopped.npz")
    result = evaluate_motion(stopped, [(_time_in(stopped, 2), Recognition("swipe_right", 0.99))])
    assert (result["cued"], result["found"], result["missed"]) == (1, 1, [])


def test_each_swipe_of_a_row_counts(tmp_path: Path) -> None:
    rec = _record_row(tmp_path / "row.npz")  # one segment: 3 swipes to the right in a row
    right = Recognition("swipe_right", 0.99)
    two = [(_time_in(rec, 0, 600), right), (_time_in(rec, 0, 2200), right)]
    result = evaluate_motion(rec, two)
    assert (result["cued"], result["found"]) == (ROW_SWIPES, 2)
    assert result["missed"] == ["swipe_right/row (1 of 3)"]
    four = [(_time_in(rec, 0, 600 + 1600 * n), right) for n in range(4)]
    result = evaluate_motion(rec, four)
    assert (result["found"], result["missed"]) == (ROW_SWIPES, [])
    assert result["unasked"] == {"a row, more swipes than made": 1}


def test_the_hand_held_before_pointing_swipes_is_right_when_named_a_gate_pose(tmp_path: Path) -> None:
    recognizer = PoseRecognizer(_PoseModel(), mirrored=True)  # names the fist "fist", the open hand "open_palm"
    rec = _record(tmp_path / "point.npz", swipe_hand="point")  # 0 fist/move, 1 the open hand held before a swipe
    result = evaluate_poses(rec, recognizer, held_poses=frozenset({"point", "open_palm"}))
    assert result["per_class"] == {"fist": 1.0, HELD: 1.0}
    result = evaluate_poses(rec, recognizer)  # the default: the index-up poses
    assert result["per_class"] == {"fist": 1.0, HELD: 0.0}
    assert result["per_segment"]["swipe_right/idle1"]["mistakes"] == [("open_palm", int((rec.segment == 1).sum()))]
    assert evaluate_poses(_record(tmp_path / "open.npz", swipe_hand="open"), recognizer)["per_class"] == {"fist": 1.0}


def test_natural_use_rate(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    result = evaluate_natural(rec, [(int(rec.t_ms[5]), Recognition("swipe_left", 0.9))])
    assert result["swipes"] == 1
    assert result["minutes"] == pytest.approx((PAUSE_S + 5.0) / 60, abs=0.01)


def test_skipped_segments_are_not_counted(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    found = [(_time_in(rec, 2), Recognition("swipe_right", 0.99))]
    result = evaluate_motion(rec, found, skip=frozenset({"swipe_right/1"}))
    assert (result["cued"], result["missed"], result["unasked"]) == (0, [], {})
    assert (result["detected"], result["not_scored"]) == (0, 1)


def test_swipes_in_a_dropped_attempt_are_not_scored(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    rec.segment[:10] = DISCARDED  # the start of the pause was dropped with R
    found = [(int(rec.t_ms[5]), Recognition("swipe_right", 0.99)), (int(rec.t_ms[40]), Recognition("swipe_up", 0.9))]
    result = evaluate_motion(rec, found)
    assert (result["detected"], result["not_scored"], result["unasked"]) == (1, 1, {"between steps": 1})


def test_swipes_right_after_a_row_its_way_are_not_scored(tmp_path: Path) -> None:
    rec = _record_row(tmp_path / "row.npz", pause_after=True)  # the row, then a pause where the hand swipes on
    end = int(rec.t_ms[rec.segment == 0][-1])
    right, left = Recognition("swipe_right", 0.99), Recognition("swipe_left", 0.99)
    result = evaluate_motion(rec, [(end + 1000, right), (end + 2000, left)])
    assert (result["not_scored"], result["after_rows"]) == (1, 1)
    assert result["unasked"] == {"between steps": 1}  # the other way: the hand coming back, not a swipe made
    result = evaluate_motion(rec, [(end + 100, right)])  # still the row's: found within _LATE_MS of its end
    assert (result["found"], result["not_scored"]) == (1, 0)


def test_manifest_tests(tmp_path: Path) -> None:
    path = tmp_path / "m.toml"
    path.write_text('[[recording]]\nfile = "a.npz"\nuse = ["pose"]\n[[test]]\nfile = "b.npz"\nuse = ["natural"]\n')
    assert [(t.file, t.use) for t in load_tests(path)] == [("b.npz", frozenset({"natural"}))]
    path.write_text('[[test]]\nfile = "c.npz"\nuse = ["pose"]\nskip = ["fist/move"]\n')
    assert load_tests(path)[0].skip == frozenset({"fist/move"})
    path.write_text('[[test]]\nfile = "b.npz"\nuse = ["swipes"]\n')
    with pytest.raises(ValueError, match="unknown use"):
        load_tests(path)


def test_the_target_needs_every_pose_and_both_swipe_shares() -> None:
    tests: dict[str, dict[str, Any]] = {
        "a.npz": {"pose": {"per_class_frames": {"fist": [99, 100], "point": [90, 100]}}},
        "b.npz": {
            "pose": {"per_class_frames": {"point": [100, 100]}},
            "motion": {"found": 19, "cued": 20, "detected": 19},
        },
        "c.npz": {"natural": {"swipes": 1}},
    }
    result = against_target(tests, 0.95)
    assert result["checks"]["each pose named right"] == {"value": 0.95, "detail": "weakest: point", "pass": True}
    assert result["checks"]["cued swipes found"]["value"] == pytest.approx(0.95)
    assert result["checks"]["detected swipes that were asked for"]["detail"] == "19/20"
    assert result["pass"]
    tests["c.npz"]["natural"]["swipes"] = 2  # one more false swipe: 19/21 < 95%
    assert not against_target(tests, 0.95)["pass"]
    assert not against_target({}, 0.95)["pass"]  # nothing measured is not a pass
