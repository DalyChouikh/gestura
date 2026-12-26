"""The trained gesture models shipped inside the package (``src/yeddin/models``).

They are trained by ``tools/train_poses.py`` and ``tools/train_swipes.py``, on our recordings and on hands of IPN Hand
(docs/DATASET.md). ``yeddin_models.json`` says from what each was made. Each file is checked against a pinned SHA-256
before it is loaded, then ``GestureModel.load`` runs its own self-check (its outputs against Keras's), so neither a
damaged file nor a swapped one reaches the app. Replacing a model means replacing the file and its hash here.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib.resources import as_file, files

from yeddin.infrastructure.gesture_model import GestureModel, ModelError
from yeddin.infrastructure.model_store import ModelStoreError, sha256_of


@dataclass(frozen=True, slots=True)
class BundledModel:
    filename: str
    sha256: str


POSE_MODEL = BundledModel("yeddin_pose.npz", "2a76411eb89c2105d8f226ffaeec6b5a948ce067096d4e543c3b283407c10e67")
MOTION_MODEL = BundledModel("yeddin_motion.npz", "b8d0301cdb3d59f4c325df0606231874bb57f5bba0fd9a4493138056f95cc8d9")


def load_bundled(model: BundledModel) -> GestureModel:
    """Load one of the shipped models; ``ModelStoreError`` if it is missing, altered or fails its self-check."""
    with as_file(files("yeddin") / "models" / model.filename) as path:
        if not path.is_file():
            raise ModelStoreError(f"The gesture model {model.filename} is missing from the installation")
        if sha256_of(path) != model.sha256:
            raise ModelStoreError(f"The gesture model {model.filename} does not match its expected SHA-256")
        try:
            return GestureModel.load(path)
        except ModelError as exc:
            raise ModelStoreError(f"The gesture model {model.filename} could not be loaded: {exc}") from exc
