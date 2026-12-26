"""The examples tools/train_poses.py makes from other people's hands."""

import json
from pathlib import Path

import numpy as np
import pytest
import strangers
import train_poses
from build_dataset import POSE_CLASSES

from handmaker import FIST, OPEN, POINT, make_hand
from yeddin.domain.features import POSE_SIZE, pose_vector
from yeddin.domain.hand import Handedness, Landmark

THUMB, INDEX, MIDDLE = Landmark.THUMB_TIP, Landmark.INDEX_TIP, Landmark.MIDDLE_TIP


def _inputs(**hand) -> np.ndarray:
    h = make_hand(**hand)
    return pose_vector(h.landmarks, h.aspect, Handedness.RIGHT, mirrored=True)[None]


def _several(x: np.ndarray, n: int) -> np.ndarray:
    return np.repeat(x, n, axis=0) + np.random.default_rng(0).normal(0, 0.005, (n, POSE_SIZE)).astype(np.float32)


def test_longer_fingers_still_touch_what_they_touched() -> None:
    longer = np.full((1, 5, 4), 1.0)
    longer[:, :, 1:] = 1.4
    for finger, tip in (("index", INDEX), ("middle", MIDDLE)):
        pinch = _inputs(extended=POINT, pinch=finger)
        other = train_poses.with_fingers(pinch, longer)
        assert train_poses.apart(other, THUMB, tip) == pytest.approx(train_poses.apart(pinch, THUMB, tip), abs=0.03)
    pointing = _inputs(extended=POINT)
    reach = [
        np.linalg.norm(train_poses.hands(x)[0, INDEX]) for x in (pointing, train_poses.with_fingers(pointing, longer))
    ]
    assert reach[1] > 1.1 * reach[0]


def test_only_clear_shapes_are_named_by_the_fingers_reach() -> None:
    found = train_poses.clear_shapes(np.concatenate([_inputs(extended=e) for e in (OPEN, FIST, POINT)]))
    assert not found["two_fingers"].any()
    for name, wrong in (("open_palm", [1, 2]), ("fist", [0, 2])):
        assert not found[name][wrong].any()


def test_a_thumb_at_the_middle_fingertip_is_never_an_example_of_pointing(tmp_path: Path) -> None:
    own = {
        "point": _several(_inputs(extended=POINT), 30),
        "pinch_index": _several(_inputs(extended=POINT, pinch="index"), 20),
        "pinch_middle": _several(_inputs(extended=POINT, pinch="middle"), 20),
    }
    y = np.concatenate([np.full(len(x), POSE_CLASSES.index(name)) for name, x in own.items()])
    np.savez(
        tmp_path / "d.npz",
        pose_x=np.concatenate(list(own.values())),
        pose_y=y,
        pose_group=np.full(len(y), "P1/x/y"),
        meta=json.dumps({"pose_classes": list(POSE_CLASSES)}),
    )
    points, resting = _several(_inputs(extended=POINT), 50), _several(_inputs(extended=POINT, pinch="middle"), 50)
    zooms = _several(_inputs(extended=POINT, pinch="index"), 10)
    doing = np.repeat([strangers.POINTING, strangers.POINTING, 12], [50, 50, 10])
    made = train_poses.examples(
        tmp_path / "d.npz", points[:5], {"someone": (np.concatenate([points, resting, zooms]), doing)}
    )
    x, labels = made["x"], made["y"]
    as_point = x[labels == POSE_CLASSES.index("point")]
    assert (train_poses.apart(as_point, THUMB, MIDDLE) > 0.3).all()
    assert len(as_point) == 30 + 5 + 50 + 30, "own, own swipes, theirs, own with their fingers"
    assert (labels == POSE_CLASSES.index("pinch_index")).sum() == 20 + 10 + 20
    assert made["weight"].min() > 0
