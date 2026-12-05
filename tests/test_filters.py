import numpy as np
import pytest

from gestura.domain.filters import Hysteresis, OneEuroFilter


def test_one_euro_constant_signal_is_unchanged():
    f = OneEuroFilter(min_cutoff=1.0, beta=0.5)
    out = [f(0.42, t / 30) for t in range(30)]
    assert out == pytest.approx([0.42] * 30)


def test_one_euro_reduces_jitter_but_follows_moves():
    rng = np.random.default_rng(0)
    t = np.arange(300) / 30
    noisy = 0.5 + rng.normal(0, 0.01, t.size)
    f = OneEuroFilter(min_cutoff=1.0, beta=0.0)
    smooth = np.array([f(x, ti) for x, ti in zip(noisy, t, strict=True)])
    assert smooth[30:].std() < noisy[30:].std() / 3

    f = OneEuroFilter(min_cutoff=1.0, beta=10.0)
    step = [f(0.0 if ti < 1 else 1.0, ti) for ti in t]
    assert step[60] > 0.9, "settles within one second after a jump"


def test_one_euro_ignores_non_increasing_time_and_resets():
    f = OneEuroFilter()
    f(1.0, 1.0)
    assert f(5.0, 1.0) == 1.0
    f.reset()
    assert f(5.0, 2.0) == 5.0


def test_hysteresis():
    h = Hysteresis(on_below=0.3, off_above=0.45)
    assert [h.update(v) for v in (0.5, 0.35, 0.29, 0.4, 0.44, 0.46, 0.35)] == [
        False,
        False,
        True,
        True,
        True,
        False,
        False,
    ]
    with pytest.raises(ValueError):
        Hysteresis(0.5, 0.4)
