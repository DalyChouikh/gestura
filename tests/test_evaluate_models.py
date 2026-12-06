"""The bookkeeping of tools/evaluate_models.py: which swipes count as found, missed, or not asked for."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from evaluate_models import against_target, evaluate_motion, evaluate_natural, load_tests

from gestura.application.gesture_recognition import Recognition
from gestura.infrastructure.recordings import DISCARDED, Recording
from test_build_dataset import PAUSE_S, ROW_SWIPES, _record, _record_row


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
