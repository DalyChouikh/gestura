"""The guided recording session's redo rules (tools/_guided.py), without a camera."""

from __future__ import annotations

from collections.abc import Iterable

import capture
import pytest
from _guided import Gate, Outcome, Step, _Session, _still, duration, load_settings

from yeddin.domain.hand import Handedness
from yeddin.infrastructure.recordings import NO_SEGMENT

STILL = (0.5, 0.5)


class _Writer:
    def __init__(self) -> None:
        self.discarded: list[int] = []

    def discard_segment(self, segment: int) -> None:
        self.discarded.append(segment)


class _Scripted(_Session):
    """A session whose gates always pass and whose timed steps return scripted outcomes."""

    def __init__(self, outcomes: Iterable[Outcome]) -> None:  # no camera, engine or settings
        self._outcomes = list(outcomes)
        self._writer = _Writer()  # type: ignore[assignment]
        self.log: list[tuple[str, object]] = []

    def _gate(self, step: Step, n: int, note: str | None = None) -> bool:
        self.log.append(("gate", note))
        return True

    def _timed(self, step: Step, n: int) -> Outcome:
        self.log.append(("timed", step.segment))
        return self._outcomes.pop(0)

    @property
    def discarded(self) -> list[int]:
        return self._writer.discarded  # type: ignore[attr-defined, no-any-return]


@pytest.mark.parametrize(
    ("points", "still"),
    [
        ([STILL] * 5, True),
        ([STILL] * 4, False),  # too few frames to tell
        ([STILL] * 4 + [None], False),  # hand lost
        ([STILL] * 4 + [(0.56, 0.5)], False),  # moved
    ],
)
def test_still(points: list[tuple[float, float] | None], still: bool) -> None:
    assert _still(points, 0.05) is still


def test_moved_still_step_is_redone_after_a_new_gate() -> None:
    session = _Scripted([Outcome.MOVED, Outcome.MOVED, Outcome.DONE])
    assert session._attempt(Step(3, 1.0, "idle", gate=Gate.STILL), 1) is Outcome.DONE
    assert session.discarded == [3, 3]
    assert [kind for kind, _ in session.log] == ["gate", "timed"] * 3
    assert str(session.log[2][1]).startswith("You moved")


def test_redo_key_counts_down_then_records_again() -> None:
    session = _Scripted([Outcome.REDO, Outcome.DONE, Outcome.DONE])
    assert session._attempt(Step(2, 1.0, "pose"), 1) is Outcome.DONE
    assert session.discarded == [2]
    assert [arg for kind, arg in session.log if kind == "timed"] == [2, NO_SEGMENT, 2]


def test_stop_during_a_redo_stops() -> None:
    session = _Scripted([Outcome.MOVED, Outcome.STOP])
    assert session._attempt(Step(1, 1.0, "idle", gate=Gate.STILL), 1) is Outcome.STOP


def test_the_other_hand_can_be_recorded_without_changing_the_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    monkeypatch.setattr("_guided.settings_file", lambda: tmp_path / "settings.json")
    assert load_settings(Handedness.LEFT).control.dominant_hand is Handedness.LEFT
    assert load_settings().control.dominant_hand is Handedness.RIGHT


def test_a_capture_of_everyday_use_takes_about_four_minutes() -> None:
    assert duration(capture.schedule(capture.SCRIPTS["everyday"])) == pytest.approx(4 * 60, abs=20)
