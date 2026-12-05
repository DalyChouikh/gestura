import json

import numpy as np
import pytest

from gestura.domain.hand import Handedness, TrackingResult
from gestura.infrastructure.recordings import (
    DISCARDED,
    NO_SEGMENT,
    LabelKind,
    Recording,
    RecordingWriter,
    Segment,
    summarize,
)
from handmaker import FIST, OPEN, make_hand

SEGMENTS = (
    Segment("open_palm/move", "open_palm", LabelKind.POSE, 4.0, "Open palm, move it"),
    Segment("open_palm/turn", "open_palm", LabelKind.POSE, 4.0, "Open palm, turn it"),
    Segment("fist/move", "fist", LabelKind.POSE, 4.0, "Fist, move it"),
)
META = {
    "frame_size": [640, 480],
    "settings": {"camera": {"mirror": True}, "control": {"dominant_hand": "Right"}},
}


def frame(t, *hands):
    return TrackingResult(t, hands, 5.0)


def test_round_trip(tmp_path):
    writer = RecordingWriter(SEGMENTS, Handedness.RIGHT)
    writer.add(frame(0, make_hand(extended=OPEN)), NO_SEGMENT)
    writer.add(frame(33, make_hand(extended=OPEN)), 0)
    writer.add(frame(66), 1)  # hand lost
    writer.add(frame(99, make_hand(extended=FIST)), 2)
    path = tmp_path / "rec.npz"
    writer.save(path, META)

    rec = Recording.load(path)
    assert rec.meta["format"] == 1
    assert rec.segments == SEGMENTS
    assert rec.labels == ["open_palm", "fist"]
    assert rec.segment.tolist() == [NO_SEGMENT, 0, 1, 2]
    assert rec.found().tolist() == [True, True, False, True]
    assert rec.label_mask("open_palm").tolist() == [False, True, True, False]
    hands = rec.hands()
    assert hands[2] is None
    assert hands[3].aspect == pytest.approx(640 / 480)
    np.testing.assert_allclose(hands[3].landmarks, make_hand(extended=FIST).landmarks)
    assert summarize(rec) == [("open_palm", 2, 0.5), ("fist", 1, 1.0)]


def test_keeps_the_dominant_hand_when_both_are_visible():
    writer = RecordingWriter(SEGMENTS, Handedness.LEFT)
    left = make_hand(handedness=Handedness.LEFT, image_xy=(0.3, 0.5))
    right = make_hand(handedness=Handedness.RIGHT, image_xy=(0.7, 0.5))
    assert writer.add(frame(0, right, left), 0) is left
    assert writer.add(frame(33, right), 0) is right  # the other hand is better than nothing


def test_discarding_an_unfinished_segment(tmp_path):
    writer = RecordingWriter(SEGMENTS, Handedness.RIGHT)
    writer.add(frame(0, make_hand()), 0)
    writer.add(frame(33, make_hand()), 1)
    writer.discard_segment(1)
    writer.save(tmp_path / "rec.npz", META)
    assert Recording.load(tmp_path / "rec.npz").segment.tolist() == [0, DISCARDED]


def test_rejects_bad_input():
    with pytest.raises(ValueError, match="unique"):
        RecordingWriter((*SEGMENTS, SEGMENTS[0]), Handedness.RIGHT)
    with pytest.raises(ValueError, match="out of range"):
        RecordingWriter(SEGMENTS, Handedness.RIGHT).add(frame(0), 3)


def test_loads_first_tuning_captures(tmp_path):
    """The two captures used to tune the mouse were saved before format 1 ("phase" instead of "segment")."""
    n = 2
    meta = {**META, "phases": [{"name": "open_palm", "seconds": 6, "instruction": "Hold an open palm"}]}
    path = tmp_path / "legacy.npz"
    np.savez_compressed(
        path,
        t_ms=np.arange(n),
        phase=np.array([-1, 0], np.int8),
        n_hands=np.ones(n, np.int8),
        handedness=np.array(["Right", "Right"]),
        score=np.ones(n, np.float32),
        image=np.zeros((n, 21, 3), np.float32),
        world=np.zeros((n, 21, 3), np.float32),
        meta=np.asarray(json.dumps(meta)),
    )
    rec = Recording.load(path)
    assert rec.segments == (Segment("open_palm", "open_palm", LabelKind.POSE, 6.0, "Hold an open palm"),)
    assert rec.mask("open_palm").tolist() == [False, True]
