"""Scale-invariant hand measurements computed from the 3-D world landmarks (metres).

Every distance is divided by the palm length (wrist -> middle-finger knuckle), so the values don't change with the
hand's distance from the camera or the user's hand size.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from gestura.domain.hand import FloatArray, Hand, Landmark

L = Landmark
_FINGERS = (  # (tip, pip) for index, middle, ring, pinky
    (L.INDEX_TIP, L.INDEX_PIP),
    (L.MIDDLE_TIP, L.MIDDLE_PIP),
    (L.RING_TIP, L.RING_PIP),
    (L.PINKY_TIP, L.PINKY_PIP),
)
#: A finger counts as extended when its tip is this much farther from the wrist than its middle joint.
EXTENDED_RATIO = 1.15
#: The thumb's last segment is short compared with its distance to the pinky knuckle, so it needs a lower ratio.
THUMB_EXTENDED_RATIO = 1.05
_MIN_PALM = 1e-6


@dataclass(frozen=True, slots=True)
class HandFeatures:
    pinch_index: float  # thumb tip <-> index tip, in palm lengths
    pinch_middle: float  # thumb tip <-> middle tip, in palm lengths
    extended: tuple[bool, bool, bool, bool, bool]  # thumb, index, middle, ring, pinky

    @property
    def extended_count(self) -> int:
        return sum(self.extended)


def _dist(points: FloatArray, a: int, b: int) -> float:
    return float(np.linalg.norm(points[a] - points[b]))


def palm_length(hand: Hand) -> float:
    return max(_dist(hand.world, L.WRIST, L.MIDDLE_MCP), _MIN_PALM)


def hand_features(hand: Hand) -> HandFeatures:
    w = hand.world
    palm = palm_length(hand)
    fingers = tuple(_dist(w, tip, L.WRIST) > EXTENDED_RATIO * _dist(w, pip, L.WRIST) for tip, pip in _FINGERS)
    # Thumb: compare against the pinky knuckle, because the thumb folds across the palm rather than towards the wrist.
    thumb = _dist(w, L.THUMB_TIP, L.PINKY_MCP) > THUMB_EXTENDED_RATIO * _dist(w, L.THUMB_IP, L.PINKY_MCP)
    return HandFeatures(
        pinch_index=_dist(w, L.THUMB_TIP, L.INDEX_TIP) / palm,
        pinch_middle=_dist(w, L.THUMB_TIP, L.MIDDLE_TIP) / palm,
        extended=(thumb, *fingers),  # type: ignore[arg-type]
    )
