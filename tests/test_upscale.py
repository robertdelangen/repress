"""AI top-end restore: only the missing band is added; the rest stays the original, in time."""
import time

import numpy as np
import pytest
from conftest import SR, music

from repress import audio, upscale


def lowpass(x, khz, sr=SR):
    from scipy.signal import butter, sosfiltfilt
    return sosfiltfilt(butter(12, khz * 1000, "lowpass", fs=sr, output="sos"), x, axis=0).astype(np.float32)


def band_db(x, lo, hi, sr=SR):
    from scipy.signal import welch
    f, p = welch(x[:, 0], sr, nperseg=4096)
    return 10 * np.log10(p[(f >= lo) & (f < hi)].sum() + 1e-30)


@pytest.mark.parametrize("sr", [44100, 48000])
def test_seams_and_resampling_are_invisible(sr):
    x = lowpass(music(25, sr=sr), 15, sr)
    y = upscale.upscale(x, sr, run=lambda a: a, cutoff_khz=15.0)    # a 'model' that changes nothing
    assert y.shape == x.shape
    assert np.max(np.abs(y - x)) < 1e-3


def test_only_the_missing_band_is_taken():
    x = lowpass(music(25), 15)
    rng = np.random.default_rng(0)
    fake = lambda a: (a * 0.9 + 0.01 * rng.standard_normal(a.shape)).astype(np.float32)   # alters everything
    y = upscale.upscale(x, SR, run=fake, cutoff_khz=15.0)
    below = lowpass(y - x, 14)
    assert 20 * np.log10(np.abs(below).max() / np.abs(x).max()) < -50                    # below: the original
    assert band_db(y, 16000, 20000) > band_db(x, 16000, 20000) + 20                     # above: new content
    k, _ = audio.lag_sure(x, y, SR)
    assert k == 0


@pytest.mark.slow
def test_apollo_restores_the_top_end():
    if not upscale.WEIGHTS.exists():
        pytest.skip("weights not fetched (tools/fetch_apollo.py)")
    x = lowpass(music(12), 16)
    t = time.time()
    y = upscale.upscale(x, SR)
    took = time.time() - t
    assert y.shape == x.shape and np.isfinite(y).all()
    assert band_db(y, 16500, 20000) > band_db(x, 16500, 20000) + 10
    assert np.abs(lowpass(y - x, 15)).max() < 1e-3
    k, _ = audio.lag_sure(x, y, SR)
    assert k == 0
    print(f"Apollo: {took:.1f} s for 12 s of audio")
