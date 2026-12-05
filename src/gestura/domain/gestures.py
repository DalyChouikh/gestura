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

#: A fist: all four fingertips closer to the wrist than this (palm lengths, image). Measured on real recordings: a
#: held fist gave 0.83-0.90 for the index; pinches, drags and normal use never had all four below 1.2 for more than
#: 0.2 s, while the index alone went down to 0.87 during a held pinch, so one finger is not enough.
FIST_MAX_REACH = 1.1


class RulePoseClassifier:
    """Finger-extension rules on scale-invariant features. Implements the ``PoseClassifier`` port."""

    def classify(self, hand: Hand, features: HandFeatures) -> Pose:
        _thumb, index, middle, ring, pinky = features.extended
        if all(features.extended) and features.pinch_index > OPEN_PALM_MIN_PINCH:
            return Pose.OPEN_PALM
        if max(features.reach) < FIST_MAX_REACH:
            return Pose.FIST
        if index and not (middle or ring or pinky):
            return Pose.POINT
        return Pose.NONE
