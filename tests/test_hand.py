import numpy as np
import pytest

from gestura.domain.hand import FINGERTIPS, HAND_CONNECTIONS, NUM_LANDMARKS, Hand, Handedness, Landmark


def test_landmark_enum_covers_all_points():
    assert [int(p) for p in Landmark] == list(range(NUM_LANDMARKS))


def test_connections_are_valid_and_unique():
    # thumb 4 + index 4 + middle 3 + ring 3 + pinky 4 + knuckle line 3
    assert len(HAND_CONNECTIONS) == 21
    assert len(set(HAND_CONNECTIONS)) == len(HAND_CONNECTIONS)
    used = {i for pair in HAND_CONNECTIONS for i in pair}
    assert used == set(range(NUM_LANDMARKS)), "every landmark is drawn"
    assert set(FINGERTIPS) <= used


def test_hand_rejects_wrong_shape():
    good = np.zeros((NUM_LANDMARKS, 3), np.float32)
    Hand(good, good, Handedness.LEFT, 0.9)
    with pytest.raises(ValueError):
        Hand(np.zeros((20, 3), np.float32), good, Handedness.LEFT, 0.9)
