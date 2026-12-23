"""Model checks with independent synthetic scans and no benchmark files."""

import numpy as np
import pytest

from app.xps.response import band, convolve, observed_fraction, oscillator, response_kernel, transport
from app.xps.joint import channel, fit, envelope
from app.xps.envelopes import FAMILIES


def test_response_interpolates_asymmetric_lines_without_inheriting_drift():
    u = np.linspace(-4, 4, 161)
    x = np.r_[300 + u, 900 + u]

    def calibration(z):
        return 20 + 800 * np.exp(-(z**2) / 0.15) + 100 * np.exp(-((z - 0.9) ** 2) / 0.2)

    kernel = response_kernel(dict(x=x, y=np.r_[calibration(u), calibration(u - 0.4)]), 600, 0.05)
    assert kernel.sum() == pytest.approx(1)
    assert abs(kernel @ u) < 0.04
    assert np.sum(kernel * u**3) > 0.01
    assert convolve(np.ones_like(x), kernel) == pytest.approx(np.ones_like(x))


@pytest.mark.parametrize("loss,args", [(transport, (3.0,)), (oscillator, (10.0, 6.0)), (band, (6.0, 2.0))])
def test_loss_cannot_create_counts_below_elastic_line(loss, args):
    impulse = np.zeros(401)
    impulse[70] = 1.0
    curve = loss(impulse, 0.1, *args)
    assert not np.any(curve[:71])
    assert 0 < curve.sum() <= 1.000001
    assert np.min(curve) >= 0


def test_held_counts_cannot_change_fraction_or_amplitudes():
    x = np.linspace(130, 148, 181)
    f = FAMILIES["pb4f"]
    a, b = [envelope(x, f, g, None, 0.0, 1.0, 0.25, 0.0, 0.1, 0.0) for g in (0, 1)]
    curves = {
        r: dict(x=x, y=120 + 4000 * ((1 - q) * a + q * b)) for r, q in [("control", 0.3), ("target", 0.42)]
    }

    def estimate():
        return fit([channel("pb4f", curves, {}, None)], 6.0, holdout=True)

    clean = estimate()
    curves["target"]["y"][2::5] += 500
    corrupted = estimate()
    assert clean["delta"] == pytest.approx(12, abs=0.1)
    assert corrupted["fractions"] == pytest.approx(clean["fractions"])
    assert corrupted["scans"][1]["area"] == pytest.approx(clean["scans"][1]["area"])
    assert corrupted["scans"][1]["validation_rms"] > 1.5


def test_cross_window_coefficient_maps_odds_and_preserves_pure_states():
    for q in (0, 0.1, 0.6, 1):
        assert observed_fraction(observed_fraction(q, 1.7), 1 / 1.7) == pytest.approx(q)
    assert observed_fraction(0.5, 1.5) == pytest.approx(0.6)
