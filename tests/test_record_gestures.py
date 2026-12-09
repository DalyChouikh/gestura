"""The recording protocol of tools/record_gestures.py: which segments a session holds."""

from __future__ import annotations

import pytest
from record_gestures import (
    POSE_LABELS,
    ROW_SUFFIX,
    ROW_SWIPES,
    SLOW_PACES,
    SWIPE_PACES,
    SWIPE_REPS,
    SWIPE_S,
    SWIPES,
    VARIATIONS,
    build,
)

from gestura.infrastructure.recordings import NO_SEGMENT, LabelKind


def test_a_full_session_has_every_pose_then_the_motions() -> None:
    segments, _ = build("all", mirrored=True)
    kinds = [s.kind for s in segments]
    assert kinds == sorted(kinds, key=lambda k: k is not LabelKind.POSE)  # poses first
    assert {s.label for s in segments if s.kind is LabelKind.POSE} == set(POSE_LABELS)


def test_only_some_poses() -> None:
    segments, steps = build("all", mirrored=True, poses=frozenset({"open_palm", "relaxed"}))
    assert [s.name for s in segments] == [
        f"{name}/{key}" for name in ("open_palm", "relaxed", "relaxed/loose") for key, _, _ in VARIATIONS
    ]
    assert {s.segment for s in steps if s.segment >= 0} == set(range(len(segments)))
    with pytest.raises(ValueError, match="unknown poses"):
        build("all", mirrored=True, poses=frozenset({"wave"}))


def test_the_no_swipe_part() -> None:
    segments, steps = build("noswipe", mirrored=True)
    assert {s.label for s in segments} == {"no_swipe"}
    assert {s.segment for s in steps if s.segment >= 0} == set(range(len(segments)))
    motions, _ = build("motions", mirrored=True)
    assert [s.name for s in motions[-len(segments) :]] == [s.name for s in segments]  # motions end with them
    everything, all_steps = build("all", mirrored=True)
    assert {s.segment for s in all_steps if s.segment >= 0} == set(range(len(everything)))
    assert len({s.name for s in everything}) == len(everything)


def test_swipes_are_asked_at_several_paces() -> None:
    segments, _ = build("motions", mirrored=True)
    swipes = [s for s in segments if s.label == "swipe_left" and not s.name.endswith(ROW_SUFFIX)]
    assert len(swipes) == SWIPE_REPS == len(SWIPE_PACES)
    assert sum("slower" in s.instruction for s in swipes) == 2
    assert sum("fast" in s.instruction for s in swipes) == 2
    assert all(s.seconds > SWIPE_S for s in swipes if "slower" in s.instruction)  # a slower swipe isn't cut off


def test_a_slow_session_asks_most_swipes_slower() -> None:
    mixed, _ = build("motions", mirrored=True)
    segments, steps = build("motions", mirrored=True, swipe_pace="slow")
    assert [(s.name, s.label) for s in segments] == [(s.name, s.label) for s in mixed]  # same labels, same names
    swipes = [s for s in segments if s.label == "swipe_up" and not s.name.endswith(ROW_SUFFIX)]
    assert len(swipes) == len(SLOW_PACES) == SWIPE_REPS
    assert sum("slower" in s.instruction for s in swipes) == 6
    assert not any("fast" in s.instruction for s in swipes)
    assert all(s.seconds > SWIPE_S for s in swipes if "slower" in s.instruction)  # a slow swipe isn't cut off
    assert all("slower" in s.instruction for s in segments if s.name.endswith(ROW_SUFFIX))
    assert {s.segment for s in steps if s.segment >= 0} == set(range(len(segments)))


def test_each_direction_has_a_row_of_swipes() -> None:
    segments, _ = build("motions", mirrored=True)
    rows = [s for s in segments if s.name.endswith(ROW_SUFFIX)]
    assert [s.label for s in rows] == [label for label, _, _ in SWIPES]
    assert all(f"{ROW_SWIPES} times in a row" in s.instruction for s in rows)


def test_swipes_are_asked_pointing() -> None:
    open_segments, open_steps = build("motions", mirrored=True, swipe_hand="open")
    segments, steps = build("motions", mirrored=True)  # pointing is the default
    assert [(s.name, s.label) for s in segments] == [(s.name, s.label) for s in open_segments]  # same labels
    rows = [s.instruction for s in segments if s.name.endswith("/row")]
    assert len(rows) == 4
    assert all("pointing" in text for text in rows)
    asks = [step.text for step in steps if "SWIPE" in step.text and step.segment == NO_SEGMENT]
    assert asks
    assert all("pointing" in text for text in asks)
    assert not any("pointing" in step.text for step in open_steps if "SWIPE" in step.text)


def test_point_and_middle_pinch_are_told_apart_by_contact() -> None:
    segments, _ = build("all", mirrored=True, poses=frozenset({"point", "pinch_middle"}))
    variants = {s.name.rsplit("/", 1)[0] for s in segments}
    assert variants == {
        "point",
        "point/loose",
        "pinch_middle/index_up",
        "pinch_middle/index_up_open",
        "pinch_middle/middle_curled",
    }
    points = [s.instruction for s in segments if s.label == "point"]
    assert all("NOT on its tip" in text for text in points)  # a thumb on the middle tip is a middle pinch
    assert all("MIDDLE tip" in s.instruction for s in segments if s.label == "pinch_middle")
