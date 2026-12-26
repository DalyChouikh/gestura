"""Trains the hand-shape model on this computer, in about a minute.

    pip install keras "jax[cpu]"
    python tools/train_poses.py DATASET --data RECORDINGS --strangers FOLDER --out yeddin_pose.npz

DATASET is what tools/build_dataset.py writes: the recorded hand shapes. They are of two people, most of them holding
still, and a model that knows only those took other people's pointing hands for a pinch in one frame of three
(docs/DIFFICULTIES.md, 2026-12-26). So it also learns from:

- the pointing hands of the recorded swipes, often fast and blurred (RECORDINGS);
- 30 people of IPN Hand (FOLDER, that of tools/strangers.py) who point, who touch their index with the thumb to zoom,
  and whose hand is clearly open, a fist or a V sign, going by the fingers' reach alone;
- the recorded shapes with those people's finger lengths. What touched still touches.

Left out: pointing hands with the thumb at the middle fingertip. In one image they are a middle pinch, whatever the
person meant; yeddin.application.pinch tells them apart by the movement.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import strangers
from build_dataset import SWIPE_DIRECTIONS, load_manifest
from train_swipes import NOISE, SIZE, keras_on_jax, turns, write

from yeddin.core.paths import data_dir
from yeddin.domain.features import POSE_SIZE, pose_vector
from yeddin.domain.hand import Handedness, Landmark
from yeddin.infrastructure.recordings import LabelKind, Recording

Array = npt.NDArray[Any]
COPIES, EPOCHS, BATCH, SEED = 4, 5, 512, 0
UNITS, DROPOUT = (192, 96), 0.3
#: How much each kind of added example counts, a class of DATASET being 1.
FAST, POINTING, NEAR, ZOOMING, CLEAR = 0.7, 0.7, 0.7, 0.5, 0.5
_MOST_FAST, _MOST_POINTING, _MOST_NEAR, _MOST_CLEAR = 6000, 300, 400, 4000  # in all; of a person (2); of a shape
_ZOOMS = (12, 13)  # classes of IPN Hand
_BY_MIDDLE, _BY_INDEX, _TOUCH = 0.3, 0.3, 0.18  # palm lengths from the thumb to a fingertip
_FINGERS = [[0, *range(first, first + 4)] for first in (1, 5, 9, 13, 17)]  # each from the wrist to the tip
_TIPS = [Landmark.INDEX_TIP, Landmark.MIDDLE_TIP, Landmark.RING_TIP, Landmark.PINKY_TIP]


def hands(x: Array) -> Array:
    return x.reshape(-1, 21, 3)


def apart(x: Array, a: Landmark, b: Landmark) -> Array:
    """The distance between two points in the image, in palm lengths."""
    return np.asarray(np.linalg.norm(hands(x)[:, a, :2] - hands(x)[:, b, :2], axis=1))


# ----------------------------------------------------------------------------------------------- other people's hands
def finger_lengths(x: Array) -> Array:
    """(5, 4): how long the parts of each finger usually are."""
    h = hands(x)
    return np.array(
        [[np.median(np.linalg.norm(h[:, f[i + 1]] - h[:, f[i]], axis=1)) for i in range(4)] for f in _FINGERS]
    )


def with_fingers(x: Array, ratio: Array) -> Array:
    """The same poses with the fingers' parts ``ratio`` (n, 5, 4) times as long. A thumb that touched the index or the
    middle fingertip, or nearly, is brought back to the same distance."""
    old = hands(x).astype(np.float64)
    new = np.zeros_like(old)
    for i, finger in enumerate(_FINGERS):
        for j in range(4):
            a, b = finger[j], finger[j + 1]
            new[:, b] = new[:, a] + (old[:, b] - old[:, a]) * ratio[:, i, j, None]
    new /= np.linalg.norm(new[:, Landmark.MIDDLE_MCP], axis=1)[:, None, None]
    thumb = _FINGERS[0]
    for finger in _FINGERS[1:3]:
        before = old[:, finger[-1]] - old[:, thumb[-1]]
        off = new[:, finger[-1]] - new[:, thumb[-1]] - before
        off[np.linalg.norm(before, axis=1) >= 0.45] = 0
        for j in (2, 3, 4):  # each gives half, the tip most
            new[:, finger[j]] -= off / 2 * (j - 1) / 3
            new[:, thumb[j]] += off / 2 * (j - 1) / 3
    return np.asarray(new.reshape(-1, POSE_SIZE), np.float32)


def clear_shapes(x: Array) -> dict[str, Array]:
    """Which hands are an open palm, a fist or a V sign beyond doubt. An open palm is spread: with its fingers close
    together, it is how some people hold a relaxed hand."""
    reach = np.linalg.norm(hands(x)[:, _TIPS], axis=2)
    thumb, index, middle, _, pinky = Landmark.THUMB_TIP, *_TIPS
    up, down = reach[:, :2] > 1.65, reach[:, 2:] < 0.95
    free = np.minimum(apart(x, thumb, index), apart(x, thumb, middle)) > 0.5
    return {
        "open_palm": (reach > 1.6).all(axis=1) & (apart(x, thumb, index) > 0.9) & (apart(x, index, pinky) > 1.0),
        "fist": (reach < 0.9).all(axis=1),
        "two_fingers": up.all(axis=1) & down.all(axis=1) & (apart(x, index, middle) > 0.4) & free,
    }


def of_stranger(folder: Path, name: str) -> tuple[Array, Array]:
    """The model's input for each frame of a video with a hand in it, and what the person does there."""
    video = strangers.load(folder, name)
    seen = np.flatnonzero(video.seen)
    x = [pose_vector(video.points[k], strangers.ASPECT, video.side, mirrored=False) for k in seen]
    return np.array(x, np.float32).reshape(-1, POSE_SIZE), video.doing[seen]


# --------------------------------------------------------------------------------------------- the recorded swipes
def pointing_in_swipes(file: Path) -> Array:
    """The model's input for each frame of a recording made with a pointing hand, where it was asked to swipe."""
    rec = Recording.load(file)
    asked = [i for i, s in enumerate(rec.segments) if s.label in SWIPE_DIRECTIONS]
    frames = np.flatnonzero(np.isin(rec.segment, asked) & rec.found())
    x = [
        pose_vector(rec.image[k], rec.aspect, Handedness(str(rec.handedness[k])), mirrored=rec.mirrored) for k in frames
    ]
    return np.array(x, np.float32).reshape(-1, POSE_SIZE)


# ------------------------------------------------------------------------------------------------------ examples
def some(x: Array, most: int, rng: np.random.Generator) -> Array:
    return x[rng.permutation(len(x))[:most]]


def examples(dataset: Path, swipes: Array, people: dict[str, tuple[Array, Array]]) -> dict[str, Array]:
    """Inputs ``x``, classes ``y``, and how much each example counts, ``weight``."""
    rng = np.random.default_rng(SEED)
    with np.load(dataset) as z:
        own, y = z["pose_x"].astype(np.float32), z["pose_y"].astype(int)
        who = np.array([str(g).split("/")[0] for g in z["pose_group"]])
        classes: list[str] = json.loads(str(z["meta"]))["pose_classes"]
    share = len(y) / len(classes)
    by_class = share / np.maximum(np.bincount(y, minlength=len(classes)), 1)
    point = classes.index("point")
    parts = [(own, y, by_class[y])]

    def add(x: Array, name: str, counts: float) -> None:
        if len(x):
            parts.append((x, np.full(len(x), classes.index(name)), np.full(len(x), counts * share / len(x))))

    fingers, pointing, near, zooming, rest = [], [], [], [], []
    for x, doing in people.values():
        points = x[doing == strangers.POINTING]
        by_index = apart(points, Landmark.THUMB_TIP, Landmark.INDEX_TIP) < _BY_INDEX
        free = apart(points, Landmark.THUMB_TIP, Landmark.MIDDLE_TIP) > _BY_MIDDLE
        fingers.append(finger_lengths(points))
        pointing.append(some(points[free & ~by_index], _MOST_POINTING, rng))
        near.append(some(points[free & by_index], _MOST_NEAR, rng))
        zooms = x[np.isin(doing, _ZOOMS)]
        index, middle = (apart(zooms, Landmark.THUMB_TIP, t) for t in (Landmark.INDEX_TIP, Landmark.MIDDLE_TIP))
        deep = np.linalg.norm(hands(zooms)[:, Landmark.THUMB_TIP] - hands(zooms)[:, Landmark.INDEX_TIP], axis=1)
        zooming.append(zooms[(index < _TOUCH) & (index + 0.03 < middle) & (deep < 2 * _TOUCH)])
        rest.append(x[~np.isin(doing, (strangers.POINTING, *_ZOOMS))])
    add(
        some(swipes[apart(swipes, Landmark.THUMB_TIP, Landmark.MIDDLE_TIP) > _BY_MIDDLE], _MOST_FAST, rng),
        "point",
        FAST,
    )
    add(np.concatenate(pointing), "point", POINTING)
    add(np.concatenate(near), "point", NEAR)
    add(np.concatenate(zooming), "pinch_index", ZOOMING)
    others = np.concatenate(rest)
    for name, which in clear_shapes(others).items():
        add(some(others[which], _MOST_CLEAR, rng), name, CLEAR)
    theirs = np.stack(fingers)[rng.integers(len(fingers), size=len(own))]
    ours = {p: finger_lengths(own[(who == p) & (y == point)]) for p in np.unique(who)}
    ratio = np.clip(theirs / np.stack([ours[p] for p in who]), 0.6, 1.6)
    parts.append((with_fingers(own, ratio), y, by_class[y]))
    x, labels, weight = (np.concatenate(p) for p in zip(*parts, strict=True))
    return {"x": x.astype(np.float32), "y": labels, "weight": weight.astype(np.float32), "classes": np.array(classes)}


# ------------------------------------------------------------------------------------------------------ training
def train(material: Path, folder: Path, seed: int) -> Path:
    """One network, saved in ``folder``: every example as it is, and COPIES times turned, resized and shaken."""
    import keras
    from keras import layers

    with np.load(material) as z:
        x, y, weight, classes = z["x"], z["y"], z["weight"], len(z["classes"])
    rng = np.random.default_rng(SEED + seed)
    keras.utils.set_random_seed(SEED + seed)
    copies = [x]
    for _ in range(COPIES):
        points = np.einsum("nij,nkj->nki", turns(len(x), rng), hands(x))
        points *= rng.uniform(1 - SIZE, 1 + SIZE, len(x))[:, None, None]
        copies.append((points + rng.normal(0, NOISE, points.shape)).reshape(x.shape).astype(np.float32))
    dense = [layer for n in UNITS for layer in (layers.Dense(n, activation="relu"), layers.Dropout(DROPOUT))]
    model = keras.Sequential([layers.Input((POSE_SIZE,)), *dense, layers.Dense(classes, activation="softmax")])
    n = COPIES + 1
    rate = keras.optimizers.schedules.CosineDecay(2e-3, n * len(x) // BATCH * EPOCHS)
    model.compile(optimizer=keras.optimizers.Adam(rate), loss="sparse_categorical_crossentropy")
    model.fit(
        np.concatenate(copies),
        np.tile(y, n),
        sample_weight=np.tile(weight, n),
        epochs=EPOCHS,
        batch_size=BATCH,
        verbose=0,
    )
    path = folder / f"{seed}.keras"
    model.save(path)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--data", type=Path, default=data_dir(), help="where the recordings are")
    parser.add_argument("--strangers", type=Path, required=True, help="the folder of tools/strangers.py")
    parser.add_argument("--out", type=Path, default=Path("yeddin_pose.npz"))
    parser.add_argument("--networks", type=int, default=5, help="their answers are averaged")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    keras_on_jax(args.jobs)
    names, _ = strangers.split(strangers.videos(args.strangers))
    files = [args.data / s.file for s in load_manifest() if LabelKind.MOTION in s.use and "motions-point" in s.file]
    with (
        ProcessPoolExecutor(args.jobs, multiprocessing.get_context("spawn")) as pool,
        tempfile.TemporaryDirectory() as tmp,
    ):
        swipes = np.concatenate(list(pool.map(pointing_in_swipes, files)))
        people: dict[str, tuple[Array, Array]] = {}
        for name, (x, doing) in zip(names, pool.map(partial(of_stranger, args.strangers), names), strict=True):
            who = strangers.person(name)
            before = people.get(who, (x[:0], doing[:0]))
            people[who] = np.concatenate([before[0], x]), np.concatenate([before[1], doing])
        material = Path(tmp) / "examples.npz"
        found = examples(args.dataset, swipes, people)
        np.savez(material, allow_pickle=False, **found)
        paths = list(pool.map(partial(train, material, Path(tmp)), range(args.networks)))
        sample = np.concatenate([some(x, 2, np.random.default_rng(k)) for k, (x, _) in enumerate(people.values())])
        about = {
            "kind": "pose",
            "classes": found["classes"].tolist(),
            "input_shape": [POSE_SIZE],
            "dataset": args.dataset.name,
            "training": {"epochs": EPOCHS, "batch": BATCH, "changed_copies": COPIES, "seed": SEED},
        }
        write(paths, sample, about, args.out)
    print(f"{args.out}: {args.networks} networks, {len(found['y'])} examples, {len(people)} strangers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
