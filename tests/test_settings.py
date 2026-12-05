import json
import logging

import pytest

from gestura.core.settings import CameraBackend, CameraSettings, Settings, TrackingSettings


def test_missing_file_gives_defaults(tmp_path):
    assert Settings.load(tmp_path / "nope.json") == Settings()


def test_round_trip(tmp_path):
    path = tmp_path / "s.json"
    original = Settings(
        camera=CameraSettings(index=2, width=1280, height=720, backend=CameraBackend.DSHOW, mirror=False),
        tracking=TrackingSettings(max_hands=2, min_detection_confidence=0.7),
    )
    original.save(path)
    assert Settings.load(path) == original
    assert not list(tmp_path.glob("*.tmp")), "temporary file left behind"


def test_invalid_values_fall_back_per_field(tmp_path, caplog):
    path = tmp_path / "s.json"
    path.write_text(
        json.dumps(
            {
                "camera": {"index": "zero", "width": 800, "backend": "nonsense", "mirror": 1, "unknown": 3},
                "tracking": {"max_hands": 2},
                "extra_section": {},
            }
        )
    )
    with caplog.at_level(logging.WARNING):
        s = Settings.load(path)
    assert s.camera.index == 0
    assert s.camera.width == 800
    assert s.camera.backend is CameraBackend.AUTO
    assert s.camera.mirror is True
    assert s.tracking.max_hands == 2
    assert "ignored" in caplog.text


def test_out_of_range_section_falls_back_to_defaults(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"tracking": {"max_hands": 5}, "camera": {"index": 1}}))
    s = Settings.load(path)
    assert s.tracking == TrackingSettings()
    assert s.camera.index == 1


@pytest.mark.parametrize("content", ["{not json", "[1, 2]"])
def test_corrupt_file_gives_defaults(tmp_path, content):
    path = tmp_path / "s.json"
    path.write_text(content)
    assert Settings.load(path) == Settings()


@pytest.mark.parametrize(
    "kwargs",
    [{"index": -1}, {"width": 0}, {"fps": 0}],
)
def test_camera_validation(kwargs):
    with pytest.raises(ValueError):
        CameraSettings(**kwargs)
