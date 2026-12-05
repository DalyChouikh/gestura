"""Static hand poses and the rule-based classifier used until our trained model replaces it (milestone 3)."""

from __future__ import annotations

from enum import StrEnum

from gestura.domain.geometry import HandFeatures
from gestura.domain.hand import Hand


class Pose(StrEnum):
    NONE = "none"
    OPEN_PALM = "open_palm"
    FIST = "fist"
    POINT = "point"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").capitalize()


#: Thumb-index distance (palm lengths) above which an open hand is not a half-closed pinch. Same value as the default
#: pinch release threshold. Measured: a relaxed open hand with the thumb near the index gave 0.56 (MediaPipe sample
#: photo), so 0.6 was too strict.
OPEN_PALM_MIN_PINCH = 0.45


class RulePoseClassifier:
    """Finger-extension rules on scale-invariant features. Implements the ``PoseClassifier`` port."""

    def classify(self, hand: Hand, features: HandFeatures) -> Pose:
        _thumb, index, middle, ring, pinky = features.extended
        if all(features.extended) and features.pinch_index > OPEN_PALM_MIN_PINCH:
            return Pose.OPEN_PALM
        if not (index or middle or ring or pinky):
            return Pose.FIST
        if index and not (middle or ring or pinky):
            return Pose.POINT
        return Pose.NONE
