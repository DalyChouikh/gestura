"""What tools/train_swipes.py does to the examples before Keras sees them."""

import json
from pathlib import Path

import numpy as np
import pytest
import train_swipes

from yeddin.domain.features import MOTION_STEPS, POSE_SIZE

CLASSES = ["none", "swipe_left", "swipe_right", "swipe_up", "swipe_down"]
MIRROR = np.array([0, 2, 1, 3, 4])


def _moving(dx: float, n: int = 40) -> np.ndarray:
    """``n`` hands that move by ``dx`` palm lengths."""
    x = np.zeros((n, MOTION_STEPS, 21, 3), np.float32)
    x[..., 0] = np.linspace(0, dx, MOTION_STEPS)[None, :, None]
    return x.reshape(n, MOTION_STEPS, POSE_SIZE)


def test_a_mirrored_swipe_goes_the_other_way() -> None:
    left = np.full(40, 1)
    x, y = train_swipes.changed(_moving(-2.0), left, MIRROR, np.random.default_rng(0))
    moved = x.reshape(40, MOTION_STEPS, 21, 3)[..., 0].mean(axis=2)
    assert set(y.tolist()) == {1, 2}
    assert ((moved[:, -1] - moved[:, 0] > 0) == (y == 2)).all()
    assert (np.abs(moved[:, -1] - moved[:, 0]) > 1.5).all()


def test_rare_classes_count_more_and_left_as_much_as_right() -> None:
    y = np.repeat(np.arange(5), [800, 30, 50, 40, 80])
    w = train_swipes.weights(y, MIRROR)
    assert w[1] == w[2] == pytest.approx(1000 / 5 / 40)
    assert w[0] == pytest.approx(1000 / 5 / 800)
    assert w[3] == pytest.approx(2 * w[4])


def test_strangers_are_none(tmp_path: Path) -> None:
    own, strangers = tmp_path / "own.npz", tmp_path / "strangers.npz"
    meta = json.dumps({"motion_classes": CLASSES})
    np.savez(own, motion_x=_moving(1, 3), motion_y=np.array([2, 0, 2]), meta=meta)
    np.savez(strangers, motion_x=_moving(1, 2))
    x, y, found = train_swipes.load(own, [strangers])
    assert (len(x), y.tolist(), found["motion_classes"]) == (5, [2, 0, 2, 0, 0], CLASSES)
