import hashlib

import pytest

from gestura.infrastructure.model_store import ModelAsset, ModelStoreError, ensure_model, sha256_of

PAYLOAD = b"fake model bytes" * 1000


def _asset(source, digest):
    return ModelAsset(name="test", url=source.as_uri(), sha256=digest, filename="model.task")


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "remote.task"
    path.write_bytes(PAYLOAD)
    return path


def test_download_verify_and_reuse(tmp_path, source):
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    calls = []
    target_dir = tmp_path / "models"
    path = ensure_model(_asset(source, digest), target_dir, progress=lambda d, t: calls.append(d))
    assert path.read_bytes() == PAYLOAD
    assert sha256_of(path) == digest
    assert calls
    assert calls[-1] == len(PAYLOAD)
    source.unlink()  # second call must not need the network/source
    assert ensure_model(_asset(source, digest), target_dir) == path


def test_checksum_mismatch_is_rejected_and_cleaned(tmp_path, source):
    target_dir = tmp_path / "models"
    with pytest.raises(ModelStoreError, match="SHA-256"):
        ensure_model(_asset(source, "0" * 64), target_dir)
    assert list(target_dir.iterdir()) == []


def test_corrupted_local_file_is_replaced(tmp_path, source):
    digest = hashlib.sha256(PAYLOAD).hexdigest()
    target_dir = tmp_path / "models"
    target_dir.mkdir()
    (target_dir / "model.task").write_bytes(b"truncated")
    path = ensure_model(_asset(source, digest), target_dir)
    assert path.read_bytes() == PAYLOAD


def test_unreachable_source_raises(tmp_path):
    asset = ModelAsset("test", (tmp_path / "missing").as_uri(), "0" * 64, "model.task")
    with pytest.raises(ModelStoreError, match="Could not download"):
        ensure_model(asset, tmp_path / "models")
