"""The recording protocol of tools/record_gestures.py: which segments a session holds."""

from __future__ import annotations

import pytest
from record_gestures import POSE_LABELS, SWIPE_PACES, SWIPE_REPS, SWIPE_S, VARIATIONS, build

from gestura.infrastructure.recordings import LabelKind


def test_a_full_session_has_every_pose_then_the_motions() -> None:
    segments, _ = build("all", mirrored=True)
    kinds = [s.kind for s in segments]
    assert kinds == sorted(kinds, key=lambda k: k is not LabelKind.POSE)  # poses first
    assert {s.label for s in segments if s.kind is LabelKind.POSE} == set(POSE_LABELS)


def test_only_some_poses() -> None:
    segments, steps = build("all", mirrored=True, poses=frozenset({"open_palm", "relaxed"}))
    assert [s.name for s in segments] == [
        f"{label}/{key}" for label in ("open_palm", "relaxed") for key, _, _ in VARIATIONS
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
    swipes = [s for s in segments if s.label == "swipe_left"]
    assert len(swipes) == SWIPE_REPS == len(SWIPE_PACES)
    assert sum("slower" in s.instruction for s in swipes) == 2
    assert sum("fast" in s.instruction for s in swipes) == 2
    assert all(s.seconds > SWIPE_S for s in swipes if "slower" in s.instruction)  # a slower swipe isn't cut off
