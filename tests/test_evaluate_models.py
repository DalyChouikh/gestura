"""The bookkeeping of tools/evaluate_models.py: which swipes count as found, missed, or not asked for."""

from __future__ import annotations

from pathlib import Path

import pytest
from evaluate_models import evaluate_motion, evaluate_natural, load_tests

from gestura.application.gesture_recognition import Recognition
from gestura.infrastructure.recordings import Recording
from test_build_dataset import PAUSE_S, _record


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


def test_natural_use_rate(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    result = evaluate_natural(rec, [(int(rec.t_ms[5]), Recognition("swipe_left", 0.9))])
    assert result["swipes"] == 1
    assert result["minutes"] == pytest.approx((PAUSE_S + 5.0) / 60, abs=0.01)


def test_skipped_segments_are_not_counted(tmp_path: Path) -> None:
    rec = _record(tmp_path / "r.npz")
    result = evaluate_motion(rec, [], skip=frozenset({"swipe_right/1"}))
    assert (result["cued"], result["missed"]) == (0, [])


def test_manifest_tests(tmp_path: Path) -> None:
    path = tmp_path / "m.toml"
    path.write_text('[[recording]]\nfile = "a.npz"\nuse = ["pose"]\n[[test]]\nfile = "b.npz"\nuse = ["natural"]\n')
    assert [(t.file, t.use) for t in load_tests(path)] == [("b.npz", frozenset({"natural"}))]
    path.write_text('[[test]]\nfile = "c.npz"\nuse = ["pose"]\nskip = ["fist/move"]\n')
    assert load_tests(path)[0].skip == frozenset({"fist/move"})
    path.write_text('[[test]]\nfile = "b.npz"\nuse = ["swipes"]\n')
    with pytest.raises(ValueError, match="unknown use"):
        load_tests(path)
