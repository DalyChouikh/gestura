"""Model inputs (gestura.domain.features): independent of hand position and size, mirrored as documented."""

from __future__ import annotations

import numpy as np
import pytest

from gestura.domain.features import (
    MOTION_SECONDS,
    MOTION_STEPS,
    POSE_SIZE,
    motion_window,
    pose_vector,
    view_points,
)
from gestura.domain.hand import Handedness, Landmark
from handmaker import OPEN, make_hand

RIGHT = Handedness.RIGHT


def _landmarks(x: float = 0.5, y: float = 0.5, scale: float = 1.0) -> np.ndarray:
    return make_hand(extended=OPEN, image_xy=(x, y), scale=scale).landmarks


def test_pose_vector_ignores_position_and_size() -> None:
    a = pose_vector(_landmarks(0.3, 0.4, 1.0), 4 / 3, RIGHT, mirrored=True)
    b = pose_vector(_landmarks(0.6, 0.7, 1.6), 4 / 3, RIGHT, mirrored=True)
    assert a.shape == (POSE_SIZE,)
    assert a.dtype == np.float32
    np.testing.assert_allclose(a, b, atol=1e-5)
    assert np.allclose(a[:3], 0.0)  # the wrist is the origin


def test_left_hand_is_mirrored_to_a_right_hand() -> None:
    right = _landmarks()
    left = right.copy()
    left[:, 0] = 1.0 - left[:, 0]  # the same hand shape, mirrored in the image
    np.testing.assert_allclose(
        pose_vector(left, 1.0, Handedness.LEFT, mirrored=True), pose_vector(right, 1.0, RIGHT, mirrored=True), atol=1e-5
    )


def test_unmirrored_camera_flips_x() -> None:
    points = _landmarks()
    a, b = view_points(points, 1.5, mirrored=True), view_points(points, 1.5, mirrored=False)
    np.testing.assert_allclose(a[:, 0], -b[:, 0])
    np.testing.assert_allclose(a[:, 1], b[:, 1])
    np.testing.assert_allclose(a[:, 0], points[:, 0] * 1.5, rtol=1e-6)  # true proportions


RECORDED_S = MOTION_SECONDS + 1.0  # the synthetic recordings are this long
END_MS = MOTION_SECONDS * 1000 + 700  # where the windows end: frames on both sides


def _moving(seconds: float = RECORDED_S, fps: float = 30.0, speed: float = 0.15) -> tuple[np.ndarray, np.ndarray]:
    """A hand moving right at ``speed`` image widths per second."""
    t = np.arange(0, seconds * 1000, 1000 / fps).astype(np.int64)
    return t, np.stack([_landmarks(0.2 + speed * ms / 1000, 0.5) for ms in t])


def test_motion_window_keeps_the_movement() -> None:
    t, points = _moving()
    window = motion_window(t, points, END_MS, 1.0, mirrored=True)
    assert window is not None
    assert window.shape == (MOTION_STEPS, POSE_SIZE)
    assert window.dtype == np.float32
    wrist_x = window[:, Landmark.WRIST * 3]
    assert np.all(np.diff(wrist_x) > 0)
    assert abs(wrist_x.mean()) < 1e-5  # relative to the wrist's mean position
    # and not on where the hand was
    _, shifted = _moving()
    shifted[:, :, 1] += 0.2
    moved = motion_window(t, shifted, END_MS, 1.0, mirrored=True)
    assert moved is not None
    np.testing.assert_allclose(window, moved, atol=1e-5)


def test_motion_window_is_resampled_to_even_times() -> None:
    t30, p30 = _moving(fps=30)
    t20, p20 = _moving(fps=20)
    a = motion_window(t30, p30, END_MS, 1.0, mirrored=True)
    b = motion_window(t20, p20, END_MS, 1.0, mirrored=True)
    assert a is not None
    assert b is not None
    np.testing.assert_allclose(a, b, atol=1e-4)  # linear motion: the frame rate doesn't matter


def test_motion_window_bridges_short_gaps_only() -> None:
    t, points = _moving()
    inside = np.flatnonzero((t >= END_MS - MOTION_SECONDS * 1000) & (t <= END_MS))
    n = len(inside)
    short = points.copy()
    short[inside[5 : 5 + n // 8]] = np.nan  # 12% of the window's frames
    assert motion_window(t, short, END_MS, 1.0, mirrored=True) is not None
    long = points.copy()
    long[inside[5 : 5 + n * 2 // 5]] = np.nan  # 40%
    assert motion_window(t, long, END_MS, 1.0, mirrored=True) is None


@pytest.mark.parametrize("end_ms", [MOTION_SECONDS * 1000 - 100, RECORDED_S * 1000 + 500])
def test_motion_window_needs_frames_on_both_sides(end_ms: float) -> None:
    t, points = _moving()
    assert motion_window(t, points, end_ms, 1.0, mirrored=True) is None
