import pytest

from gestura.core.metrics import Ema, RateMeter


def test_ema_first_sample_initialises():
    ema = Ema(alpha=0.5)
    assert ema.value == 0.0
    assert ema.update(10) == 10
    assert ema.update(20) == 15


def test_ema_rejects_bad_alpha():
    with pytest.raises(ValueError):
        Ema(alpha=0)


def test_rate_meter_with_fake_clock():
    now = [0.0]
    meter = RateMeter(alpha=1.0, clock=lambda: now[0])
    assert meter.tick() == 0.0  # no interval yet
    for _ in range(3):
        now[0] += 0.04
        rate = meter.tick()
    assert rate == pytest.approx(25.0)
    meter.reset()
    assert meter.rate == 0.0
