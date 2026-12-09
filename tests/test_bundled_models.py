"""The trained models shipped with the app load, pass their self-check, and are refused when altered."""

import shutil

import pytest

from gestura.application.gesture_recognition import NONE, SWIPE_POSES
from gestura.infrastructure import bundled_models
from gestura.infrastructure.bundled_models import MOTION_MODEL, POSE_MODEL, BundledModel, load_bundled
from gestura.infrastructure.model_store import ModelStoreError


def test_the_shipped_models_load():
    pose, motion = load_bundled(POSE_MODEL), load_bundled(MOTION_MODEL)
    assert set(SWIPE_POSES) <= set(pose.classes)
    assert {"open_palm", "fist", "two_fingers", "thumbs_up", "thumbs_down"} <= set(pose.classes)
    assert NONE in motion.classes
    assert {"swipe_left", "swipe_right", "swipe_up", "swipe_down"} <= set(motion.classes)


def test_an_altered_or_missing_model_is_refused(tmp_path, monkeypatch):
    package = tmp_path / "gestura"
    shutil.copytree(bundled_models.files("gestura") / "models", package / "models")  # type: ignore[arg-type]
    monkeypatch.setattr(bundled_models, "files", lambda _name: package)
    assert load_bundled(POSE_MODEL).classes  # the copy is fine
    with pytest.raises(ModelStoreError, match="SHA-256"):
        load_bundled(BundledModel(POSE_MODEL.filename, "0" * 64))
    with pytest.raises(ModelStoreError, match="missing"):
        load_bundled(BundledModel("nope.npz", POSE_MODEL.sha256))
