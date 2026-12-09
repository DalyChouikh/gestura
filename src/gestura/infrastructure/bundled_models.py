"""The trained gesture models shipped inside the package (``src/gestura/models``).

They are round 15 (docs/DIFFICULTIES.md), trained in ``notebooks/train_gestures.ipynb`` on the dataset named in
``gestura_models.json``, which also lists every recording it came from. Each file is checked against a pinned SHA-256
before it is loaded, then ``GestureModel.load`` runs its own self-check (its outputs against Keras's), so neither a
damaged file nor a swapped one reaches the app. Replacing a model means replacing the file and its hash here.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import as_file, files

from gestura.infrastructure.gesture_model import GestureModel, ModelError
from gestura.infrastructure.model_store import ModelStoreError, sha256_of


@dataclass(frozen=True, slots=True)
class BundledModel:
    filename: str
    sha256: str


POSE_MODEL = BundledModel("gestura_pose.npz", "78f069c8897ae2dfb926096d0cab70c45d8ccb11f89d8eebff08e50067965e14")
MOTION_MODEL = BundledModel("gestura_motion.npz", "ed3f9c724b6bb74d61f88d68d4b80887c67cd561ddc9f475e02499c3ec798505")


def load_bundled(model: BundledModel) -> GestureModel:
    """Load one of the shipped models; ``ModelStoreError`` if it is missing, altered or fails its self-check."""
    with as_file(files("gestura") / "models" / model.filename) as path:
        if not path.is_file():
            raise ModelStoreError(f"The gesture model {model.filename} is missing from the installation")
        if sha256_of(path) != model.sha256:
            raise ModelStoreError(f"The gesture model {model.filename} does not match its expected SHA-256")
        try:
            return GestureModel.load(path)
        except ModelError as exc:
            raise ModelStoreError(f"The gesture model {model.filename} could not be loaded: {exc}") from exc
