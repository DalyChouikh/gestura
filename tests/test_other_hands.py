"""Recorded movements given to other hands (tools/other_hands.py)."""

import numpy as np
import other_hands
import pytest
import strangers

from handmaker import POINT, make_hand
from yeddin.domain.features import MOTION_STEPS, POSE_SIZE
from yeddin.domain.hand import Handedness


def _hand(extended: object) -> np.ndarray:
    points = make_hand(extended=extended, image_xy=(0.5, 0.5)).landmarks.astype(np.float64)  # type: ignore[arg-type]
    return (points - points[0]) / np.linalg.norm(points[9] - points[0])


def _flick() -> np.ndarray:
    """A pointing hand that goes 1.2 palm lengths to the left in 10 steps, and turns a little."""
    u = np.clip((np.arange(MOTION_STEPS) - 36) / 10, 0, 1)
    window = np.repeat(_hand(POINT)[None], MOTION_STEPS, axis=0)
    turn = 0.3 * u
    x, y = window[..., 0].copy(), window[..., 1].copy()
    window[..., 0] = np.cos(turn)[:, None] * x + np.sin(turn)[:, None] * y - 1.2 * u[:, None]
    window[..., 1] = -np.sin(turn)[:, None] * x + np.cos(turn)[:, None] * y
    return window


def _path(window: np.ndarray) -> np.ndarray:
    middle = window.mean(axis=1)
    return np.asarray(middle - middle[0])


def test_a_hand_that_borrows_its_own_movement_is_unchanged() -> None:
    flick = _flick()
    lent = other_hands.lend(flick, np.repeat(flick[:1], MOTION_STEPS, axis=0))
    assert np.abs(lent - (flick - flick[:, 0].mean(axis=0))).max() < 1e-4


def test_the_movement_is_kept_and_so_is_the_shape_of_the_other_hand() -> None:
    rng = np.random.default_rng(0)
    other = _hand(POINT) * [0.8, 1.1, 1.0]
    lent = other_hands.lend(_flick(), np.repeat(other[None], MOTION_STEPS, axis=0) + rng.normal(0, 0.01, (48, 21, 3)))
    assert np.abs(_path(lent) - _path(_flick())).max() < 0.1

    def lengths(points: np.ndarray) -> np.ndarray:
        d = np.linalg.norm(points[1:] - points[0], axis=1)
        return np.asarray(d / d.mean())

    end = lengths(lent[-1])
    assert np.abs(end - lengths(other)).max() < np.abs(end - lengths(_hand(POINT))).max() / 2
    assert 0.005 < (lent[:30] - lent[:30].mean(axis=0)).std() < 0.02, "the noise of the other hand"


@pytest.mark.parametrize("speed", [0.7, 1.4])
def test_another_speed_ends_at_the_same_place(speed: float) -> None:
    window = other_hands.at_speed(_flick(), speed)
    assert np.allclose(window[-1], _flick()[-1])
    began = [int(np.argmax(np.abs(_path(w)).max(axis=1) > 0.05)) for w in (window, _flick())]
    assert (began[0] > began[1]) == (speed > 1)


def test_another_size_moves_as_much_further() -> None:
    assert _path(other_hands.at_size(_flick(), 1.5))[-1] == pytest.approx(1.5 * _path(_flick())[-1])


def _video(side: Handedness, drift: float = 0.0) -> strangers.Video:
    """A pointing hand that drifts slowly to the right, by ``drift`` image widths in 80 frames."""
    at = 0.4 + drift * np.linspace(0, 1, 80)
    points = np.stack([make_hand(extended=POINT, image_xy=(x, 0.5)).landmarks for x in at.tolist()])
    return strangers.Video("1CM1_4_R_#1", side, points.astype(np.float32), np.full(80, strangers.POINTING))


def test_hands_to_lend_only_point_and_lose_their_slow_movement() -> None:
    hands = other_hands.still_hands(_video(Handedness.RIGHT, drift=0.1))
    assert len(hands) > 3
    assert all(np.abs(_path(h.astype(float))[5:-5]).max() < 0.15 for h in hands)
    assert other_hands.still_hands(_video(Handedness.RIGHT, drift=0.4)) == [], "it moves too far"
    other = _video(Handedness.RIGHT)
    other.doing[40] = 2
    assert other_hands.still_hands(other) == [], "it does something else"


def test_left_hands_are_mirrored() -> None:
    right, left = (other_hands.still_hands(_video(side))[0] for side in (Handedness.RIGHT, Handedness.LEFT))
    assert np.allclose(left[..., 0], -right[..., 0], atol=1e-2)


def test_everything_is_lent_and_not_only_swipes() -> None:
    y = np.array([0, 2, 0, 0, 1])
    x = np.zeros((5, MOTION_STEPS, POSE_SIZE), np.float32)
    which = other_hands.chosen(x, y, np.zeros(len(y), bool), np.random.default_rng(0))
    assert sorted(y[which].tolist()) == [0] * 3 + [1] * other_hands.COPIES + [2] * other_hands.COPIES


def test_every_example_of_a_wind_up_is_lent_once() -> None:
    x = np.zeros((6, MOTION_STEPS, POSE_SIZE), np.float32)
    y, wind_ups = np.array([0, 0, 3, 3, 0, 4]), np.array([False, True, False, True, False, False])
    which = other_hands.chosen(x, y, wind_ups, np.random.default_rng(0))
    assert np.bincount(which).tolist() == [1, 1, other_hands.COPIES, 1, 1, other_hands.COPIES]
