"""The NumPy model runner, checked against plain-loop versions of each Keras layer written independently here."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gestura.infrastructure.gesture_model import FORMAT, GestureModel, ModelError

RNG = np.random.default_rng(7)


# ------------------------------------------------------------------ reference layers (loops, Keras definitions)
def _act(x: np.ndarray, name: str) -> np.ndarray:
    if name == "relu":
        return np.asarray(np.maximum(x, 0))
    if name == "softmax":
        e = np.exp(x - x.max(-1, keepdims=True))
        return np.asarray(e / e.sum(-1, keepdims=True))
    return x


def _ref_conv1d(x: np.ndarray, kernel: np.ndarray, bias: np.ndarray, spec: dict[str, Any]) -> np.ndarray:
    n, length, _ = x.shape
    size, _, out_ch = kernel.shape
    stride, dil = spec["strides"], spec["dilation_rate"]
    span = (size - 1) * dil + 1
    if spec["padding"] == "same":  # TensorFlow's rule: the extra padding goes on the right
        left = (span - 1) // 2
        out_len = length
    else:
        left = 0
        out_len = (length - span) // stride + 1
    out = np.zeros((n, out_len, out_ch))
    for b in range(n):
        for t in range(out_len):
            for k in range(size):
                i = t * stride + k * dil - left
                if 0 <= i < length:
                    out[b, t] += x[b, i] @ kernel[k]
    return _act(out + bias, spec["activation"])


def _ref_forward(layers: list[dict[str, Any]], weights: list[list[np.ndarray]], x: np.ndarray) -> np.ndarray:
    for spec, w in zip(layers, weights, strict=True):
        kind = spec["type"]
        if kind == "Dense":
            x = _act(x @ w[0] + w[1], spec["activation"])
        elif kind == "Conv1D":
            x = _ref_conv1d(x, w[0], w[1], spec)
        elif kind == "MaxPooling1D":
            p, s = spec["pool_size"], spec["strides"]
            x = np.stack([x[:, t * s : t * s + p].max(1) for t in range((x.shape[1] - p) // s + 1)], axis=1)
        elif kind == "GlobalAveragePooling1D":
            x = x.mean(1)
    return x


# --------------------------------------------------------------------------------------------- helpers
def _conv(filters: int, size: int, cin: int, **spec: Any) -> tuple[dict[str, Any], list[np.ndarray]]:
    options = {"padding": "same", "strides": 1, "dilation_rate": 1, "activation": "relu"} | spec
    return {"type": "Conv1D", **options}, [RNG.normal(0, 0.3, (size, cin, filters)), RNG.normal(0, 0.1, filters)]


def _dense(units: int, cin: int, activation: str = "relu") -> tuple[dict[str, Any], list[np.ndarray]]:
    return {"type": "Dense", "activation": activation}, [RNG.normal(0, 0.3, (cin, units)), RNG.normal(0, 0.1, units)]


def _plain(kind: str, **spec: Any) -> tuple[dict[str, Any], list[np.ndarray]]:
    return {"type": kind, **spec}, []


def _write(
    path: Path,
    parts: list[tuple[dict[str, Any], list[np.ndarray]]],
    input_shape: tuple[int, ...],
    *,
    check_y: np.ndarray | None = None,
    more: tuple[list[tuple[dict[str, Any], list[np.ndarray]]], ...] = (),
    **spec_changes: Any,
) -> np.ndarray:
    """Writes a model file the way the training notebook does: ``parts``, and the networks in ``more`` (same layers,
    other weights), averaged. Returns its self-check inputs."""
    layers = [dict(s, weights=len(w)) for s, w in parts]
    members = [[[a.astype(np.float32) for a in w] for _, w in m] for m in [parts, *more]]
    check_x = RNG.normal(0, 1, (6, *input_shape)).astype(np.float32)
    if check_y is None:
        outs = [_ref_forward(layers, weights, check_x.astype(np.float64)) for weights in members]
        check_y = np.mean(outs, axis=0).astype(np.float32)
    n_classes = check_y.shape[1]
    spec = {
        "format": FORMAT,
        "members": len(members),
        "classes": [f"c{i}" for i in range(n_classes)],
        "input_shape": list(input_shape),
        "layers": layers,
    } | spec_changes
    arrays: dict[str, Any] = {
        f"m{m}_layer{i}_{j}": a
        for m, weights in enumerate(members)
        for i, w in enumerate(weights)
        for j, a in enumerate(w)
    }
    np.savez_compressed(path, spec=json.dumps(spec), check_x=check_x, check_y=check_y, **arrays)
    return check_x


MOTION_LIKE = [
    _conv(8, 3, 6),
    _conv(8, 3, 8),
    _plain("MaxPooling1D", pool_size=2, strides=2, padding="valid"),
    _conv(12, 3, 8),
    _plain("GlobalAveragePooling1D"),
    _plain("Dropout", rate=0.3),
    _dense(10, 12),
    _dense(5, 10, "softmax"),
]


# ----------------------------------------------------------------------------------------------- tests
def test_motion_like_model_matches_the_reference(tmp_path: Path) -> None:
    check_x = _write(tmp_path / "motion.npz", MOTION_LIKE, (24, 6))
    model = GestureModel.load(tmp_path / "motion.npz")  # passes its self-check
    assert model.classes == ("c0", "c1", "c2", "c3", "c4")
    probs = model.predict(check_x)
    assert probs.shape == (6, 5)
    assert probs.dtype == np.float32
    np.testing.assert_allclose(probs.sum(1), 1.0, atol=1e-5)
    np.testing.assert_allclose(model.predict_one(check_x[0]), probs[0], atol=1e-6)


def test_pose_like_model_matches_the_reference(tmp_path: Path) -> None:
    parts = [_dense(16, 63), _plain("Dropout", rate=0.3), _dense(9, 16, "softmax")]
    _write(tmp_path / "pose.npz", parts, (63,))
    assert GestureModel.load(tmp_path / "pose.npz").input_shape == (63,)


def test_conv_options_match_the_reference(tmp_path: Path) -> None:
    parts = [
        _conv(4, 3, 3, padding="valid", strides=2),
        _conv(4, 2, 4, padding="same"),  # even size: Keras pads the extra column on the right
        _conv(5, 3, 4, padding="valid", dilation_rate=2, activation="linear"),
        _plain("GlobalAveragePooling1D"),
        _dense(3, 5, "softmax"),
    ]
    _write(tmp_path / "conv.npz", parts, (17, 3))
    GestureModel.load(tmp_path / "conv.npz")


def test_outputs_that_differ_from_keras_are_refused(tmp_path: Path) -> None:
    wrong = np.full((6, 5), 0.2, np.float32)
    _write(tmp_path / "m.npz", MOTION_LIKE, (24, 6), check_y=wrong)
    with pytest.raises(ModelError, match="differ from Keras"):
        GestureModel.load(tmp_path / "m.npz")


@pytest.mark.parametrize(
    ("parts", "message"),
    [
        ([_plain("LSTM"), _dense(3, 4, "softmax")], "unsupported layer 'LSTM'"),
        ([_dense(3, 63, "gelu")], "unsupported activation 'gelu'"),
        ([_plain("MaxPooling1D", pool_size=2, strides=2, padding="same")], "unsupported MaxPooling1D padding"),
    ],
)
def test_unsupported_models_are_refused(
    tmp_path: Path, parts: list[tuple[dict[str, Any], list[np.ndarray]]], message: str
) -> None:
    _write(tmp_path / "m.npz", parts, (63,), check_y=np.zeros((6, 3), np.float32))
    with pytest.raises(ModelError, match=message):
        GestureModel.load(tmp_path / "m.npz")


def test_bad_files_are_refused(tmp_path: Path) -> None:
    _write(tmp_path / "new.npz", [_dense(3, 63, "softmax")], (63,), format=FORMAT + 1)
    with pytest.raises(ModelError, match="format"):
        GestureModel.load(tmp_path / "new.npz")
    (tmp_path / "broken.npz").write_bytes(b"not a model")
    with pytest.raises(ModelError, match="unreadable"):
        GestureModel.load(tmp_path / "broken.npz")
    with pytest.raises(ModelError, match="unreadable"):
        GestureModel.load(tmp_path / "missing.npz")


def test_several_networks_are_averaged(tmp_path: Path) -> None:
    pose = [_dense(16, 63), _dense(9, 16, "softmax")]
    others = tuple([_dense(16, 63), _dense(9, 16, "softmax")] for _ in range(2))
    check_x = _write(tmp_path / "ensemble.npz", pose, (63,), more=others)
    model = GestureModel.load(tmp_path / "ensemble.npz")  # its self-check holds the average
    assert model.members == 3
    layers = [dict(s, weights=len(w)) for s, w in pose]
    alone = [_ref_forward(layers, [w for _, w in m], check_x.astype(np.float64)) for m in [pose, *others]]
    np.testing.assert_allclose(model.predict(check_x), np.mean(alone, axis=0), atol=1e-5)
    assert not np.allclose(alone[0], alone[1], atol=1e-3)  # the networks do differ


def test_single_network_files_still_load(tmp_path: Path) -> None:
    parts = [_dense(16, 63), _dense(9, 16, "softmax")]
    layers = [dict(s, weights=len(w)) for s, w in parts]
    check_x = RNG.normal(0, 1, (6, 63)).astype(np.float32)
    check_y = _ref_forward(layers, [w for _, w in parts], check_x.astype(np.float64)).astype(np.float32)
    spec = {"format": 1, "classes": [f"c{i}" for i in range(9)], "input_shape": [63], "layers": layers}
    arrays: dict[str, Any] = {
        f"layer{i}_{j}": a.astype(np.float32) for i, (_, w) in enumerate(parts) for j, a in enumerate(w)
    }
    np.savez_compressed(tmp_path / "old.npz", spec=json.dumps(spec), check_x=check_x, check_y=check_y, **arrays)
    assert GestureModel.load(tmp_path / "old.npz").members == 1


def test_a_missing_network_is_refused(tmp_path: Path) -> None:
    _write(tmp_path / "m.npz", [_dense(3, 63, "softmax")], (63,), members=2)  # says 2, holds 1
    with pytest.raises(ModelError, match="unreadable"):
        GestureModel.load(tmp_path / "m.npz")
    _write(tmp_path / "none.npz", [_dense(3, 63, "softmax")], (63,), members=0)
    with pytest.raises(ModelError, match="no network"):
        GestureModel.load(tmp_path / "none.npz")


def test_wrong_input_shape(tmp_path: Path) -> None:
    _write(tmp_path / "m.npz", [_dense(3, 63, "softmax")], (63,))
    with pytest.raises(ValueError, match="takes inputs of shape"):
        GestureModel.load(tmp_path / "m.npz").predict(np.zeros((1, 62), np.float32))
