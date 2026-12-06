"""Model inputs: hand landmarks turned into fixed-size vectors that don't depend on where the hand is or its size.

The dataset builder (tools/build_dataset.py) and live inference both use these functions, so a model always sees
its inputs computed exactly as in training. Change them only together with ``FEATURES_VERSION`` and retrain.

Every input is expressed *as the user sees the preview*: when the camera image is not mirrored, x is flipped, so
"left" always means the user's left. Distances are in palm lengths (wrist -> middle-finger knuckle) measured on the
image landmarks in true proportions (see ``Hand.image_points``).

- **Pose** (one frame): the 21 points relative to the wrist, 63 values. A left hand is mirrored so it looks like a
  right hand; one model then serves both. Orientation is kept on purpose: it is what tells thumbs up from down.
- **Motion** (a short sequence): ``MOTION_STEPS`` frames resampled at even times over the last ``MOTION_SECONDS``,
  relative to the wrist's mean position over the window. The movement is kept, so a swipe's direction shows. Hands
  are not mirrored here: a swipe to the left must stay a swipe to the left.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from gestura.domain.geometry import palm_length
from gestura.domain.hand import NUM_LANDMARKS, FloatArray, Handedness, Landmark

FEATURES_VERSION = 2
POSE_SIZE = NUM_LANDMARKS * 3

#: A swipe's core movement (10% -> 90% of its distance) takes 0.1-0.6 s, and the hand comes back about 0.15 s after
#: it ends. A gentle swipe moves as fast as the hand coming back after another swipe (P2's left swipes peak at 1.0
#: image widths/s, P1's returns at 0.99-1.19), so only what came before tells them apart. 1.6 s holds a swipe and
#: its return together (0.8-1.3 s for 90% of them); 0.8 s (features version 1) held one or the other.
MOTION_SECONDS = 1.6
MOTION_STEPS = 48  # 30 per second, the camera's rate
MOTION_MAX_MISSING = 0.25  # windows where the hand is missing more often than this are not used


def view_points(landmarks: FloatArray, aspect: float, *, mirrored: bool) -> FloatArray:
    """(..., 21, 3) image landmarks in true proportions, as seen in the preview (x flipped if not mirrored)."""
    sign = 1.0 if mirrored else -1.0
    return np.asarray(landmarks * np.array((sign * aspect, 1.0, aspect), np.float32), np.float32)


def pose_vector(landmarks: FloatArray, aspect: float, handedness: Handedness, *, mirrored: bool) -> FloatArray:
    """(63,) float32: one hand's shape, relative to the wrist and in palm lengths, mirrored to a right hand."""
    points = view_points(landmarks, aspect, mirrored=mirrored)
    points = (points - points[Landmark.WRIST]) / palm_length(points)
    if handedness is Handedness.LEFT:
        points[:, 0] *= -1
    return np.asarray(points.reshape(POSE_SIZE), np.float32)


def motion_window(
    t_ms: npt.NDArray[np.int64],
    landmarks: FloatArray,
    end_ms: float,
    aspect: float,
    *,
    mirrored: bool,
) -> FloatArray | None:
    """(MOTION_STEPS, 63) float32 for the ``MOTION_SECONDS`` ending at ``end_ms``, or None if it can't be built.

    ``t_ms``: (N,) increasing frame times; ``landmarks``: (N, 21, 3) image landmarks, NaN where no hand was found.
    Frames are linearly interpolated to even times, which also bridges short gaps; None when the window starts
    before the first frame, ends after the last, or the hand is missing in more than ``MOTION_MAX_MISSING`` of it.
    """
    start_ms = end_ms - MOTION_SECONDS * 1000
    if len(t_ms) < 2 or start_ms < t_ms[0] or end_ms > t_ms[-1]:
        return None
    inside = (t_ms >= start_ms) & (t_ms <= end_ms)
    found = ~np.isnan(landmarks[:, 0, 0])
    if not inside.any() or (~found[inside]).mean() > MOTION_MAX_MISSING:
        return None
    # interpolate from the found frames around the window, one landmark coordinate at a time
    near = found & (t_ms >= start_ms - 200) & (t_ms <= end_ms + 200)
    if near.sum() < 2:
        return None
    times = np.linspace(start_ms, end_ms, MOTION_STEPS)
    flat = landmarks[near].reshape(-1, POSE_SIZE)
    resampled = np.stack([np.interp(times, t_ms[near], flat[:, k]) for k in range(POSE_SIZE)], axis=1)
    points = view_points(
        resampled.reshape(MOTION_STEPS, NUM_LANDMARKS, 3).astype(np.float32), aspect, mirrored=mirrored
    )
    scale = float(np.median([palm_length(p) for p in points]))
    points = (points - points[:, Landmark.WRIST].mean(axis=0)) / scale
    return np.asarray(points.reshape(MOTION_STEPS, POSE_SIZE), np.float32)
