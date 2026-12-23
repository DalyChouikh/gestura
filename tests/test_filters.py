import numpy as np
import pytest

from gestura.domain.filters import Glide, Hysteresis, OneEuroFilter, PointFilter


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


def test_point_filter_keeps_a_diagonal_straight_and_a_rest_still():
    rng = np.random.default_rng(0)
    f = PointFilter()
    path = [f((0.2 + 0.4 * k / 30, 0.3 + 0.1 * k / 30), k / 30)[0] for k in range(60)]
    assert all((y - 0.3) == pytest.approx((x - 0.2) / 4, abs=1e-9) for x, y in path)
    _, velocity = f((0.2 + 0.4 * 2, 0.5), 2.0)
    assert velocity == pytest.approx((0.4, 0.1), rel=0.05)

    f = PointFilter()
    noisy = rng.normal(0.5, 0.001, (200, 2))
    smooth = np.array([f(tuple(p), k / 30)[0] for k, p in enumerate(noisy)])
    assert smooth[60:].std() < noisy[60:].std() / 2.5


def test_glide_moves_evenly_between_frames_and_stops_where_it_is_told():
    glide = Glide()
    shown = []
    for tick in range(480):  # 2 s at 240 Hz: 1 s moving at 1 unit/s, then at rest
        t = tick / 240
        if tick % 8 == 0:  # a camera frame
            glide.aim(t, (min(t, 1.0), 0.0), (1.0 if t < 1 else 0.0, 0.0))
        shown.append(glide.at(t)[0])
    steps = np.diff(shown)
    moving = steps[60:230]
    assert moving.std() < 0.35 * moving.mean(), "30 positions a second shown as they come would give 2.6"
    assert max(shown) < 1.04
    assert shown[-1] == pytest.approx(1.0, abs=1e-4)
    assert glide.settled


def test_glide_does_not_run_away_when_the_camera_stops():
    glide = Glide()
    glide.aim(0.0, (0.0, 0.0))
    glide.aim(0.03, (0.1, 0.0), (2.0, 0.0))
    assert glide.at(3.0)[0] <= 0.1 + 2.0 * Glide.HORIZON_S + 1e-6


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
