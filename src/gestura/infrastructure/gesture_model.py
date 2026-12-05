"""Runs Gestura's trained gesture models with NumPy.

The models are trained with Keras (notebooks/train_gestures.ipynb), which saves each one as an ``.npz`` file: the
layer list, their weights, and a self-check, i.e. sample inputs with the outputs Keras gave for them. Loading a model
runs the self-check and refuses the model if the outputs differ, so a wrong layer implementation or a damaged file
can't reach the app.

Why NumPy and not a model runtime: the models are small (tens of thousands of weights) and use a handful of layer
types, so their forward pass is a few array operations. LiteRT would add ~43 MB of libraries and needs the
Microsoft Visual C++ runtime, which not every PC has (see docs/DIFFICULTIES.md).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

FORMAT = 1
#: Largest difference allowed between our outputs and Keras's on the self-check samples (probabilities).
CHECK_TOLERANCE = 1e-4

FloatArray = npt.NDArray[np.float32]
_Layer = Callable[[FloatArray], FloatArray]


class ModelError(Exception):
    """The model file is missing, damaged, unsupported, or fails its self-check."""


def _activation(name: str) -> Callable[[FloatArray], FloatArray]:
    if name == "linear":
        return lambda x: x
    if name == "relu":
        return lambda x: np.asarray(np.maximum(x, 0), np.float32)
    if name == "softmax":

        def softmax(x: FloatArray) -> FloatArray:
            e = np.exp(x - x.max(axis=-1, keepdims=True))
            return np.asarray(e / e.sum(axis=-1, keepdims=True), np.float32)

        return softmax
    raise ModelError(f"unsupported activation {name!r}")


def _dense(spec: Mapping[str, Any], kernel: FloatArray, bias: FloatArray) -> _Layer:
    act = _activation(spec["activation"])
    return lambda x: act(x @ kernel + bias)


def _conv1d(spec: Mapping[str, Any], kernel: FloatArray, bias: FloatArray) -> _Layer:
    """Keras Conv1D, channels last. ``kernel``: (size, in, out)."""
    size, stride, dilation = kernel.shape[0], int(spec["strides"]), int(spec["dilation_rate"])
    span = (size - 1) * dilation + 1
    if spec["padding"] not in ("same", "valid") or (spec["padding"] == "same" and stride != 1):
        raise ModelError(f"unsupported Conv1D padding {spec['padding']!r} with strides {stride}")
    act = _activation(spec["activation"])

    def conv(x: FloatArray) -> FloatArray:
        if spec["padding"] == "same":
            left = (span - 1) // 2
            x = np.pad(x, ((0, 0), (left, span - 1 - left), (0, 0)))
        windows = np.lib.stride_tricks.sliding_window_view(x, span, axis=1)[:, ::stride, :, ::dilation]
        return act(np.einsum("nlck,kco->nlo", windows, kernel) + bias)

    return conv


def _max_pool1d(spec: Mapping[str, Any]) -> _Layer:
    size, stride = int(spec["pool_size"]), int(spec["strides"])
    if spec["padding"] != "valid":
        raise ModelError(f"unsupported MaxPooling1D padding {spec['padding']!r}")
    return lambda x: np.lib.stride_tricks.sliding_window_view(x, size, axis=1)[:, ::stride].max(axis=-1)


def _build(spec: Mapping[str, Any], weights: list[FloatArray]) -> _Layer:
    kind = spec["type"]
    expected = {"Dense": 2, "Conv1D": 2}.get(kind, 0)
    if len(weights) != expected:
        raise ModelError(f"{kind} needs {expected} weight arrays, the file has {len(weights)}")
    if kind == "Dense":
        return _dense(spec, *weights)
    if kind == "Conv1D":
        return _conv1d(spec, *weights)
    if kind == "MaxPooling1D":
        return _max_pool1d(spec)
    if kind == "GlobalAveragePooling1D":
        return lambda x: x.mean(axis=1)
    if kind == "Dropout":  # only active while training
        return lambda x: x
    raise ModelError(f"unsupported layer {kind!r}")


@dataclass(frozen=True, slots=True)
class GestureModel:
    """A trained classifier: ``predict`` gives one probability per class."""

    name: str
    classes: tuple[str, ...]
    input_shape: tuple[int, ...]
    meta: Mapping[str, Any]
    _layers: tuple[_Layer, ...]

    @classmethod
    def load(cls, path: Path) -> GestureModel:
        try:
            with np.load(path) as z:
                arrays = {k: z[k] for k in z.files}
            spec = json.loads(str(arrays.pop("spec")))
            if spec.get("format") != FORMAT:
                raise ModelError(f"model format {spec.get('format')!r}, this Gestura reads format {FORMAT}")
            layers = tuple(
                _build(layer, [arrays[f"layer{i}_{j}"].astype(np.float32) for j in range(layer["weights"])])
                for i, layer in enumerate(spec["layers"])
            )
            check_x, check_y = arrays["check_x"].astype(np.float32), arrays["check_y"].astype(np.float32)
            model = cls(path.stem, tuple(spec["classes"]), tuple(spec["input_shape"]), spec, layers)
        except ModelError:
            raise
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            raise ModelError(f"{path.name}: unreadable model file ({exc})") from exc
        model._self_check(check_x, check_y)
        return model

    def predict(self, x: FloatArray) -> FloatArray:
        """(N, *input_shape) -> (N, classes) probabilities."""
        if x.shape[1:] != self.input_shape:
            raise ValueError(f"{self.name} takes inputs of shape {self.input_shape}, not {x.shape[1:]}")
        out = x.astype(np.float32, copy=False)
        for layer in self._layers:
            out = layer(out)
        return np.asarray(out, np.float32)

    def predict_one(self, x: FloatArray) -> FloatArray:
        return np.asarray(self.predict(x[None])[0], np.float32)

    def _self_check(self, x: FloatArray, expected: FloatArray) -> None:
        try:
            got = self.predict(x)
        except ValueError as exc:
            raise ModelError(f"{self.name}: self-check failed ({exc})") from exc
        if got.shape != expected.shape or len(self.classes) != got.shape[1]:
            raise ModelError(f"{self.name}: self-check output shape {got.shape}, expected {expected.shape}")
        diff = float(np.abs(got - expected).max())
        if not diff <= CHECK_TOLERANCE:
            raise ModelError(f"{self.name}: outputs differ from Keras by {diff:.2g} (> {CHECK_TOLERANCE})")
