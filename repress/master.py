"""Loudness and a clean true-peak limiter (what tools like Platinum Notes do, done openly).

Loudness is measured the broadcast way (ITU-R BS.1770 / EBU R128 via pyloudnorm), the track is
turned up or down to the target, and a look-ahead limiter catches peaks so nothing clips, also
between samples (checked at 4x oversampling). Worked offline, so the 'look-ahead' adds no delay.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage, signal

TARGETS = {"streaming": -14.0, "club": -9.0}
CEILING_DB = -1.0
ATTACK_MS, RELEASE_MS = 2.0, 120.0


def loudness(x: np.ndarray, sr: int) -> float:
    import pyloudnorm
    return float(pyloudnorm.Meter(sr).integrated_loudness(x.astype(np.float64)))


def _true_peak_env(x: np.ndarray) -> np.ndarray:
    up = signal.resample_poly(x, 4, 1, axis=0)
    pk = np.abs(up).max(axis=1)
    return pk[: len(pk) // 4 * 4].reshape(-1, 4).max(axis=1)[: len(x)]


def limit(x: np.ndarray, sr: int, ceiling_db: float = CEILING_DB) -> np.ndarray:
    ceiling = 10 ** (ceiling_db / 20)
    y = x.astype(np.float64)
    for _ in range(3):
        env = _true_peak_env(y)
        env = np.pad(env, (0, len(y) - len(env)), mode="edge") if len(env) < len(y) else env
        g = np.minimum(1.0, ceiling / np.maximum(env, 1e-9))
        if g.min() >= 0.999:
            break
        a = max(1, int(ATTACK_MS * 1e-3 * sr))
        g = ndimage.minimum_filter1d(g, 2 * a + 1)             # look ahead and behind: gain is down before the peak
        rel = np.exp(-1.0 / (RELEASE_MS * 1e-3 * sr))
        sm = signal.lfilter([1 - rel], [1, -rel], g)            # slow recovery after a peak ...
        sm = np.minimum(sm, signal.lfilter([1 - rel], [1, -rel], g[::-1])[::-1])   # ... both ways: no delay
        g = np.minimum(g, np.minimum(sm, 1.0))
        g = ndimage.uniform_filter1d(g, 2 * a + 1)             # no hard corners (no clicks)
        y = y * g[:, None]
    return np.clip(y, -ceiling, ceiling).astype(np.float32)


def master(x: np.ndarray, sr: int, target: str) -> tuple[np.ndarray, float, float]:
    """Returns (mastered, loudness before, loudness after)."""
    before = loudness(x, sr)
    if not np.isfinite(before):
        return x, before, before
    target_lufs = TARGETS[target]
    gain_db = target_lufs - before
    y, after = x, before
    for _ in range(4):                       # the limiter takes a little loudness away: aim again
        y = limit(x * 10 ** (gain_db / 20), sr)
        after = loudness(y, sr)
        if abs(after - target_lufs) < 0.3 or gain_db - (target_lufs - before) > 4:
            break
        gain_db += target_lufs - after
    return y, before, after
