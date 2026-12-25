"""Trains the swipe model on this computer, without a graphics card.

    pip install keras "jax[cpu]" scipy
    python tools/train_swipes.py DATASET --strangers NONE [NONE ...] --out yeddin_motion.npz

DATASET is what tools/build_dataset.py writes: the recorded swipes, and what isn't one. NONE is what
`tools/strangers.py --windows` writes: other people who only move a pointing hand. Without them, the model takes such
movements for swipes several times a minute (docs/DIFFICULTIES.md, 2026-12-25).

The networks and the random changes are those of notebooks/train_gestures.ipynb, which still trains the pose model.
Two things differ: the changed copies are made as they are needed instead of all being held in memory, and the learning
rate falls during the training, so that 12 rounds do instead of 60.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from yeddin.domain.features import FEATURES_VERSION, MOTION_SECONDS, MOTION_STEPS, POSE_SIZE

Array = npt.NDArray[Any]
COPIES, EPOCHS, BATCH, SEED = 2, 12, 256, 100
TURNS, SIZE, NOISE = (20, 20, 15), 0.1, 0.02  # degrees around x, y and z; share; palm lengths


def load(dataset: Path, strangers: list[Path]) -> tuple[Array, Array, dict[str, Any]]:
    """Inputs and classes, those of ``dataset`` first, and what it says about itself."""
    with np.load(dataset) as z:
        meta = json.loads(str(z["meta"]))
        xs, ys = [z["motion_x"].astype(np.float16)], [z["motion_y"].astype(int)]
    none = meta["motion_classes"].index("none")
    for path in strangers:
        with np.load(path) as z:
            xs.append(z["motion_x"].astype(np.float16))
            ys.append(np.full(len(xs[-1]), none))
    return np.concatenate(xs), np.concatenate(ys), meta


def turns(n: int, rng: np.random.Generator) -> Array:
    """(n, 3, 3) small random rotations."""
    x, y, z = (rng.uniform(-np.radians(a), np.radians(a), n) for a in TURNS)
    one, zero = np.ones(n), np.zeros(n)

    def matrix(*rows: tuple[Array, Array, Array]) -> Array:
        return np.stack([np.stack(r, -1) for r in rows], -2)

    around_x = matrix((one, zero, zero), (zero, np.cos(x), -np.sin(x)), (zero, np.sin(x), np.cos(x)))
    around_y = matrix((np.cos(y), zero, np.sin(y)), (zero, one, zero), (-np.sin(y), zero, np.cos(y)))
    around_z = matrix((np.cos(z), -np.sin(z), zero), (np.sin(z), np.cos(z), zero), (zero, zero, one))
    return np.asarray(around_z @ around_y @ around_x, np.float32)


def changed(x: Array, y: Array, mirror: Array, rng: np.random.Generator) -> tuple[Array, Array]:
    """The same movements by a hand held and measured a little differently, half of them mirrored."""
    n = len(x)
    points = np.einsum("nij,nfkj->nfki", turns(n, rng), x.reshape(n, MOTION_STEPS, -1, 3))
    points *= rng.uniform(1 - SIZE, 1 + SIZE, n).astype(np.float32)[:, None, None, None]
    points += rng.normal(0, NOISE, points.shape).astype(np.float32)
    flip = rng.random(n) < 0.5
    points[flip, ..., 0] *= -1
    return points.reshape(x.shape), np.where(flip, mirror[y], y)


def weights(y: Array, mirror: Array) -> Array:
    """Rare classes count more; left and right are as rare as each other, because half of the copies are mirrored.
    ``y`` is without the strangers: counted with them, swipes weighed twice as much, and the hand coming back in a row
    of swipes was taken for one more often."""
    counts = np.bincount(y, minlength=len(mirror))
    return np.asarray(len(y) / (len(mirror) * np.maximum((counts + counts[mirror]) / 2, 1)), np.float32)


def network(classes: int) -> Any:
    import keras
    from keras import layers

    return keras.Sequential(
        [
            layers.Input((MOTION_STEPS, POSE_SIZE)),
            layers.Conv1D(64, 3, padding="same", activation="relu"),
            layers.Conv1D(64, 3, padding="same", activation="relu"),
            layers.MaxPooling1D(2),
            layers.Conv1D(96, 3, padding="same", activation="relu"),
            layers.GlobalAveragePooling1D(),
            layers.Dropout(0.3),
            layers.Dense(64, activation="relu"),
            layers.Dense(classes, activation="softmax"),
        ]
    )


def train(dataset: Path, strangers: list[Path], folder: Path, seed: int) -> Path:
    """One network, saved in ``folder``."""
    import keras

    started = time.time()
    x, y, meta = load(dataset, strangers)
    names = meta["motion_classes"]
    other = {"swipe_left": "swipe_right", "swipe_right": "swipe_left"}
    mirror = np.array([names.index(other.get(c, c)) for c in names])
    weight = weights(load(dataset, [])[1], mirror)
    rng = np.random.default_rng(SEED + seed)
    keras.utils.set_random_seed(SEED + seed)

    class Batches(keras.utils.PyDataset):  # type: ignore[misc]
        """In each round, every example once as it is and COPIES times changed."""

        def __init__(self) -> None:
            super().__init__()
            self.on_epoch_end()

        def on_epoch_end(self) -> None:
            self.order = rng.permutation(len(y) * (COPIES + 1))

        def __len__(self) -> int:
            return len(self.order) // BATCH

        def __getitem__(self, i: int) -> tuple[Array, Array, Array]:
            picked = self.order[i * BATCH : (i + 1) * BATCH]
            at, copy = picked % len(y), picked >= len(y)
            some, labels = x[at].astype(np.float32), y[at].copy()
            if copy.any():
                some[copy], labels[copy] = changed(some[copy], labels[copy], mirror, rng)
            return some, labels, weight[y[at]]

    batches, model = Batches(), network(len(names))
    rate = keras.optimizers.schedules.CosineDecay(2e-3, len(batches) * EPOCHS)
    model.compile(optimizer=keras.optimizers.Adam(rate), loss="sparse_categorical_crossentropy")
    fitted = model.fit(batches, epochs=EPOCHS, shuffle=False, verbose=0)
    path = folder / f"{seed}.keras"
    model.save(path)
    print(f"network {seed}: loss {fitted.history['loss'][-1]:.4f}, {time.time() - started:.0f} s", flush=True)
    return path


def export(paths: list[Path], dataset: Path, strangers: list[Path], out: Path) -> None:
    """The file Yeddin runs (yeddin/infrastructure/gesture_model.py), with a check of its answers against Keras's."""
    import keras

    models = [keras.models.load_model(p) for p in paths]
    x, y, meta = load(dataset, strangers)
    public = np.arange(len(load(dataset, [])[1]), len(y))  # the file is published: no one's own recordings in it
    rng = np.random.default_rng(SEED)
    sample = x[rng.choice(public, 32, replace=False)] if len(public) else rng.normal(0, 1, (32, *x.shape[1:]))
    sample = sample.astype(np.float32)
    described = []
    for layer in models[0].layers:
        kind, spec = type(layer).__name__, {"type": type(layer).__name__, "weights": len(layer.get_weights())}
        if kind in ("Dense", "Conv1D"):
            spec["activation"] = layer.activation.__name__
        if kind == "Conv1D":
            spec |= {"padding": layer.padding, "strides": layer.strides[0], "dilation_rate": layer.dilation_rate[0]}
        if kind == "MaxPooling1D":
            spec |= {"pool_size": layer.pool_size[0], "strides": layer.strides[0], "padding": layer.padding}
        described.append(spec)
    spec = {
        "format": 2,
        "members": len(models),
        "kind": "motion",
        "classes": meta["motion_classes"],
        "input_shape": [MOTION_STEPS, POSE_SIZE],
        "features_version": FEATURES_VERSION,
        "motion_seconds": MOTION_SECONDS,
        "motion_steps": MOTION_STEPS,
        "layers": described,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "dataset": dataset.name,
        "strangers": [p.name for p in strangers],
        "training": {"epochs": EPOCHS, "batch": BATCH, "changed_copies": COPIES, "seed": SEED},
    }
    arrays = {
        f"m{m}_layer{i}_{j}": w
        for m, model in enumerate(models)
        for i, layer in enumerate(model.layers)
        for j, w in enumerate(layer.get_weights())
    }
    answers = np.mean([m.predict(sample, verbose=0) for m in models], axis=0)
    np.savez_compressed(out, spec=json.dumps(spec), check_x=sample, check_y=answers, **arrays)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--strangers", type=Path, nargs="*", default=[])
    parser.add_argument("--out", type=Path, default=Path("yeddin_motion.npz"))
    parser.add_argument("--networks", type=int, default=10, help="their answers are averaged")
    parser.add_argument("--jobs", type=int, default=4, help="networks trained at the same time, about 1.5 GB each")
    args = parser.parse_args()
    os.environ.setdefault("KERAS_BACKEND", "jax")
    if args.jobs > 1:  # one processor core each: faster together than one after the other with all cores
        os.environ.setdefault("XLA_FLAGS", "--xla_cpu_multi_thread_eigen=false intra_op_parallelism_threads=1")
        os.environ.setdefault("OMP_NUM_THREADS", "1")
    with tempfile.TemporaryDirectory() as folder:
        one = partial(train, args.dataset, args.strangers, Path(folder))
        with ProcessPoolExecutor(args.jobs, multiprocessing.get_context("spawn")) as pool:
            paths = list(pool.map(one, range(args.networks)))
        export(paths, args.dataset, args.strangers, args.out)

    from yeddin.infrastructure.gesture_model import GestureModel

    print(f"{args.out}: {GestureModel.load(args.out).members} networks, same answers as Keras")
    return 0


if __name__ == "__main__":
    sys.exit(main())
