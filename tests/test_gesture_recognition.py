"""Live recognition (gestura.application.gesture_recognition) with stand-in models whose answers are known."""

from __future__ import annotations

import numpy as np
import pytest

from gestura.application.gesture_recognition import NONE, PoseGate, PoseRecognizer, Recognition, SwipeDetector
from gestura.domain.features import MOTION_STEPS, POSE_SIZE
from gestura.domain.hand import Handedness, Landmark
from handmaker import FIST, OPEN, make_hand

FRAME_MS = 33


class _SwipeModel:
    """'swipe_right' (or 'swipe_left') with ``confidence`` when the wrist moved right (left) by over half a palm
    length in the window."""

    classes = (NONE, "swipe_right", "swipe_left")
    input_shape = (MOTION_STEPS, POSE_SIZE)

    def __init__(self, confidence: float = 0.97) -> None:
        self.confidence = confidence
        self.calls = 0

    def predict(self, x: np.ndarray) -> np.ndarray:
        self.calls += 1
        dx = x[:, -1, 0] - x[:, 0, 0]
        right = np.where(dx > 0.5, self.confidence, 0.01)
        left = np.where(dx < -0.5, self.confidence, 0.01)
        return np.stack([1 - right - left, right, left], axis=1).astype(np.float32)


class _PoseModel:
    """'fist' when the middle fingertip is close to the wrist, else 'open_palm'."""

    classes = ("open_palm", "fist")
    input_shape = (POSE_SIZE,)

    def predict(self, x: np.ndarray) -> np.ndarray:
        tip = x.reshape(len(x), 21, 3)[:, Landmark.MIDDLE_TIP, :2]
        fist = np.linalg.norm(tip, axis=1) < 1.3
        return np.stack([np.where(fist, 0.1, 0.9), np.where(fist, 0.9, 0.1)], axis=1).astype(np.float32)


def _feed(detector: SwipeDetector, xs: list[float | None], start_ms: int = 0) -> list[tuple[int, Recognition]]:
    found = []
    for k, x in enumerate(xs):
        t = start_ms + k * FRAME_MS
        hand = None if x is None else make_hand(extended=OPEN, image_xy=(x, 0.5))
        if (r := detector.update(t, hand)) is not None:
            found.append((t, r))
    return found


def _swipe(still_frames: int = 40, move_frames: int = 9, after_frames: int = 40) -> list[float | None]:
    xs: list[float | None] = [0.3] * still_frames
    xs += [0.3 + 0.3 * (k + 1) / move_frames for k in range(move_frames)]
    return xs + [0.6] * after_frames


def test_one_movement_gives_one_swipe() -> None:
    found = _feed(SwipeDetector(_SwipeModel(), mirrored=True), _swipe())
    assert len(found) == 1
    t, r = found[0]
    assert r.label == "swipe_right"
    assert r.confidence == pytest.approx(0.97)
    assert 40 * FRAME_MS <= t <= (40 + 9 + 5) * FRAME_MS  # right after the movement, not seconds later


def test_a_second_swipe_counts_after_the_cooldown() -> None:
    xs = _swipe(after_frames=20) + _swipe(still_frames=30)  # jump back to the start, then swipe again
    found = _feed(SwipeDetector(_SwipeModel(), mirrored=True, cooldown_ms=800, opposite_ms=10_000), xs)
    assert [r.label for _, r in found] == ["swipe_right", "swipe_right"]
    assert found[1][0] - found[0][0] >= 800
    assert len(_feed(SwipeDetector(_SwipeModel(), mirrored=True, cooldown_ms=5000, opposite_ms=10_000), xs)) == 1


def _swipe_and_back(pause_frames: int) -> list[float | None]:
    back = [0.6 - 0.3 * (k + 1) / 9 for k in range(9)]
    return _swipe(after_frames=pause_frames) + back + [0.3] * 40


def test_the_way_back_is_ignored_for_opposite_ms() -> None:
    def labels(opposite_ms: float, pause_frames: int) -> list[str]:
        detector = SwipeDetector(_SwipeModel(), mirrored=True, opposite_ms=opposite_ms)
        return [r.label for _, r in _feed(detector, _swipe_and_back(pause_frames))]

    assert labels(0, 40) == ["swipe_right", "swipe_left"]  # without the rule, the way back counts
    assert labels(2500, 40) == ["swipe_right"]  # back 1.6 s later: ignored
    assert labels(2500, 90) == ["swipe_right", "swipe_left"]  # back 3.2 s later: a new swipe
    by_default = SwipeDetector(_SwipeModel(), mirrored=True)  # the app's rule ignores a way back 1.6 s later
    assert [r.label for _, r in _feed(by_default, _swipe_and_back(40))] == ["swipe_right"]
    with pytest.raises(ValueError, match="opposite_ms"):
        SwipeDetector(_SwipeModel(), mirrored=True, opposite_ms=-1)


def test_below_the_threshold_nothing_counts() -> None:
    assert _feed(SwipeDetector(_SwipeModel(confidence=0.85), mirrored=True, threshold=0.9), _swipe()) == []
    assert _feed(SwipeDetector(_SwipeModel(confidence=0.93), mirrored=True), _swipe()) == []  # default 0.95


def test_a_still_hand_never_swipes() -> None:
    model = _SwipeModel()
    assert _feed(SwipeDetector(model, mirrored=True), [0.4] * 100) == []
    assert model.calls > 50  # it was asked every frame once the window was full


def test_a_lost_hand_is_bridged_or_ignored() -> None:
    xs = _swipe()
    xs[43] = xs[44] = None  # a short gap during the swipe: still found
    assert len(_feed(SwipeDetector(_SwipeModel(), mirrored=True), xs)) == 1
    assert _feed(SwipeDetector(_SwipeModel(), mirrored=True), [None] * 80) == []


def test_reset_and_bad_input() -> None:
    detector = SwipeDetector(_SwipeModel(), mirrored=True)
    _feed(detector, _swipe())
    with pytest.raises(ValueError, match="increase"):
        detector.update(0, None)
    detector.reset()
    assert len(_feed(detector, _swipe(), start_ms=10_000)) == 1
    with pytest.raises(ValueError, match="threshold"):
        SwipeDetector(_SwipeModel(), mirrored=True, threshold=0)
    with pytest.raises(ValueError, match="shape"):
        SwipeDetector(_PoseModel(), mirrored=True)
    old = _SwipeModel()
    old.input_shape = (MOTION_STEPS // 2, POSE_SIZE)  # a model built for another window length
    with pytest.raises(ValueError, match="shape"):
        SwipeDetector(old, mirrored=True)


def test_pose_recognizer() -> None:
    recognizer = PoseRecognizer(_PoseModel(), mirrored=True)
    open_hand, fist = make_hand(extended=OPEN), make_hand(extended=FIST)
    assert recognizer.recognize(open_hand).label == "open_palm"
    assert recognizer.recognize(open_hand).confidence == pytest.approx(0.9)
    assert recognizer.recognize(fist).label == "fist"
    assert [r.label for r in recognizer.recognize_all([fist, open_hand])] == ["fist", "open_palm"]
    assert recognizer.recognize_all([]) == []
    left = make_hand(extended=FIST, handedness=Handedness.LEFT)
    assert recognizer.recognize(left).label == "fist"
    with pytest.raises(ValueError, match="shape"):
        PoseRecognizer(_SwipeModel(), mirrored=True)


def _feed_shapes(detector: SwipeDetector, frames: list[tuple[float, frozenset[str]]]) -> list[tuple[int, Recognition]]:
    """Like ``_feed``, each frame with its hand shape too."""
    found = []
    for k, (x, extended) in enumerate(frames):
        t = k * FRAME_MS
        if (r := detector.update(t, make_hand(extended=extended, image_xy=(x, 0.5)))) is not None:
            found.append((t, r))
    return found


def _gated(poses: tuple[str, ...] = ("fist",), **options: float) -> SwipeDetector:
    gate = PoseGate(PoseRecognizer(_PoseModel(), mirrored=True), poses, **options)
    return SwipeDetector(_SwipeModel(), mirrored=True, gate=gate)


def _held_then_swipe(held_frames: int, open_frames: int = 0) -> list[tuple[float, frozenset[str]]]:
    """Open hand, the gate pose (a fist here) held still, maybe an open hand again, then a swipe with an open hand."""
    frames = [(0.3, OPEN)] * max(0, 40 - held_frames - open_frames) + [(0.3, FIST)] * held_frames
    frames += [(0.3, OPEN)] * open_frames
    return frames + [(x, OPEN) for x in _swipe(still_frames=0)]  # type: ignore[misc]


def test_with_a_gate_a_swipe_counts_only_after_the_pose_was_held() -> None:
    assert [r.label for _, r in _feed_shapes(_gated(), _held_then_swipe(15))] == ["swipe_right"]
    assert _feed_shapes(_gated(), _held_then_swipe(0)) == []  # the same movement, never holding the pose
    # held only 3 frames (0.1 s), or 2 s before the swipe: not held just before it
    assert _feed_shapes(_gated(), _held_then_swipe(3)) == []
    assert _feed_shapes(_gated(), _held_then_swipe(10, open_frames=60)) == []
    assert len(_feed_shapes(_gated(lookback_ms=3000), _held_then_swipe(10, open_frames=60))) == 1


def test_the_gate_can_require_a_confident_pose() -> None:
    assert len(_feed_shapes(_gated(confidence=0.85), _held_then_swipe(15))) == 1  # the stand-in says 0.9
    assert _feed_shapes(_gated(confidence=0.95), _held_then_swipe(15)) == []
    with pytest.raises(ValueError, match="share"):
        _gated(share=0)


def _open_swipe() -> list[tuple[float, frozenset[str]]]:
    return [(x, OPEN) for x in _swipe(still_frames=0) if x is not None]


def test_the_gate_can_require_a_still_hand() -> None:
    drifting = [(0.3 + 0.004 * k, FIST) for k in range(15)]  # the fist held, drifting 0.04 in 0.3 s
    frames = [(0.3, OPEN)] * 25 + drifting + _open_swipe()
    assert len(_feed_shapes(_gated(), frames)) == 1  # without the option, a moving hand arms the gate
    assert len(_feed_shapes(_gated(still=0.05), frames)) == 1
    assert _feed_shapes(_gated(still=0.02), frames) == []
    assert len(_feed_shapes(_gated(still=0.02), _held_then_swipe(15))) == 1  # held still
    with pytest.raises(ValueError, match="still"):
        _gated(still=0)


def test_the_gate_can_stay_open_after_a_swipe() -> None:
    again = [(0.3, OPEN)] * 30 + _open_swipe()
    frames = _held_then_swipe(15)[:-20] + again  # back to the start, then a second swipe without holding the fist

    def labels(keep_ms: float) -> list[str]:
        gate = PoseGate(PoseRecognizer(_PoseModel(), mirrored=True), ("fist",), keep_ms=keep_ms)
        detector = SwipeDetector(_SwipeModel(), mirrored=True, opposite_ms=10_000, gate=gate)
        return [r.label for _, r in _feed_shapes(detector, frames)]

    assert labels(0) == ["swipe_right"]  # the fist was held over 1.5 s before the second swipe
    assert labels(3000) == ["swipe_right", "swipe_right"]
    with pytest.raises(ValueError, match="keep_ms"):
        _gated(keep_ms=-1)


def test_the_gate_takes_any_of_several_poses() -> None:
    assert len(_feed_shapes(_gated(("point", "fist")), _held_then_swipe(15))) == 1
    assert _feed_shapes(_gated(("point", "pinch_middle")), _held_then_swipe(15)) == []
    assert len(_feed_shapes(_gated(("fist", "open_palm")), _held_then_swipe(0))) == 1  # the open hand held is one
    with pytest.raises(ValueError, match="collection"):
        PoseGate(PoseRecognizer(_PoseModel(), mirrored=True), "fist")
