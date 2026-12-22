"""Each step does its job and never moves the music in time."""
import numpy as np
import pytest
from conftest import SR, damage, music, rip

from repress import audio, declick, denoise, hum, master


def aligned(a, b, sr=SR):
    k, sure = audio.lag_sure(a, b, sr)
    return k == 0


def err_db(ref, y, idx=None):
    d = (y - ref) if idx is None else (y[idx] - ref[idx])
    r = ref if idx is None else ref[idx]
    return 10 * np.log10(np.sum(d.astype(np.float64) ** 2) / (np.sum(r.astype(np.float64) ** 2) + 1e-30) + 1e-30)


def audible_err_db(ref, y, sr=SR):
    """Error above 20 Hz: what the rumble filter takes away below that is sub-sonic."""
    from scipy.signal import butter, sosfiltfilt
    sos = butter(4, 20, "highpass", fs=sr, output="sos")
    return err_db(sosfiltfilt(sos, ref, axis=0), sosfiltfilt(sos, y, axis=0))


def test_declick_removes_clicks_keeps_the_rest():
    x = music(20)
    y, pos = damage(x, hiss_db=-90, hum=False, clicks=10)
    out, n = declick.declick(y, SR, 0.5)
    assert aligned(x, out)
    near = np.zeros(len(x), bool)
    for p in pos:
        near[p:p + 60] = True
    assert err_db(x, out, near) < err_db(x, y, near) - 10          # clicks: at least 10 dB less error
    far = ~np.convolve(near, np.ones(2000), "same").astype(bool)
    assert np.allclose(out[far], y[far], atol=1e-6)                 # everywhere else: untouched
    assert n >= len(pos) * 0.7


def test_a_click_in_both_channels_counts_once():
    x = music(10)
    y = x.copy()
    spots = [SR * 2, SR * 4 + 123, SR * 7 + 999]
    for p in spots:                                                  # the same tick in left and right
        tt = np.arange(12)
        y[p:p + 12, :] += (0.6 * np.exp(-tt / 3) * np.cos(2 * np.pi * tt / 5))[:, None]
    marks = []
    _, n = declick.declick(y, SR, 0.5, marks=marks)
    assert n == len(marks)
    for p in spots:
        assert any(abs(m - p) < SR // 1000 * 3 for m in marks)
    assert n <= len(spots) + 2


def test_hum_and_rumble_only_when_present():
    x = rip(music(30, bpm=123, kick_hz=46))                         # hum is judged in the lead-in and run-out
    y, _ = damage(x, hiss_db=-70, clicks=0)
    out, lines = hum.dehum(y, SR)
    assert 50.0 in lines and 100.0 in lines
    assert aligned(x, out)
    t = np.arange(len(y)) / SR
    line = lambda z: abs(np.sum(z[:, 0] * np.exp(-2j * np.pi * 50 * t))) * 2 / len(z)   # the steady 50 Hz part
    assert 20 * np.log10(line(y) / line(out)) > 15
    for clean in (rip(music(30)), music(30), rip(music(30, bpm=100, kick_hz=60))):
        noisy, _ = damage(clean, hiss_db=-70, clicks=0, hum=False)
        clean_out, clean_lines = hum.dehum(noisy, SR)
        assert clean_lines == []                                     # kicks and bass lines are not hum
        assert audible_err_db(noisy, clean_out) < -40                # only the rumble filter: nothing audible changes


def test_hum_forced_and_off():
    x = music(20)
    _, lines = hum.dehum(x, SR, mode="60")
    assert lines == [60.0, 120.0, 180.0]
    out, lines = hum.dehum(x, SR, mode="off", rumble=False)
    assert lines == [] and np.allclose(out, x, atol=1e-6)


def test_denoise_lowers_hiss_keeps_music():
    x = rip(music(20))
    y, _ = damage(x, hiss_db=-42, hum=False, clicks=0)
    out = denoise.denoise(y, SR, "light")
    assert aligned(x, out)
    assert err_db(x, out) < err_db(x, y) - 3                         # closer to the clean music than before
    lead = slice(int(0.5 * SR), int(3.5 * SR))
    assert 10 * np.log10((y[lead] ** 2).mean() / (out[lead] ** 2).mean()) > 5   # the groove noise itself: way down
    loud = np.abs(x[:, 0]) > 0.2
    assert np.corrcoef(out[loud, 0], x[loud, 0])[0, 1] > 0.99        # the music itself is intact
    medium = denoise.denoise(y, SR, "medium")
    assert err_db(x, medium) < err_db(x, out) + 1


def test_denoise_without_lead_in_never_makes_it_worse():
    x = music(20)
    y, _ = damage(x, hiss_db=-42, hum=False, clicks=0)
    for strength in ("light", "medium"):
        assert err_db(x, denoise.denoise(y, SR, strength)) < err_db(x, y) - 1


@pytest.mark.parametrize("target", ["streaming", "club"])
def test_master_hits_loudness_and_ceiling(target):
    x = music(20) * 0.3
    out, before, after = master.master(x, SR, target)
    assert abs(after - master.TARGETS[target]) < 1.0
    assert master._true_peak_env(out).max() <= 10 ** (-1.0 / 20) * 1.01
    assert aligned(x, out)
