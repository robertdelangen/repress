"""Restore the missing top end with Apollo (AI, CC BY-SA 4.0, github.com/JusperLee/Apollo).

Many vinyl rips on the internet went through a lossy encoder that cut everything above 16 kHz,
and some records are simply dull. Apollo was trained to rebuild that band. It only runs when the
track actually stops early (no point 'fixing' a full-range file), at 44.1 kHz (its training rate;
other rates are converted there and back). Worked in 20-second pieces with 2 seconds of real
audio on both sides that are thrown away afterwards: Apollo is unreliable right at the edge of
its input, and that used to cause a hiccup at every seam.

Only the band that was missing is taken from Apollo: everything below the original cut-off stays
the original, sample for sample. The crossover is a zero-phase Butterworth pair (low + high add up
to exactly one), so nothing moves in time and nothing that was there is coloured.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np

SR = 44100
PIECE_S, CONTEXT_S, FADE_S = 20, 2, 0.5          # 20 s pieces: context overhead 25 % instead of 50 %
FULL_RANGE_KHZ = 19.5
WEIGHTS = Path(__file__).resolve().parent / "weights" / "apollo.pt"
_MODEL = None


def model():
    global _MODEL
    if _MODEL is None:
        import torch
        from .apollo.model import Apollo
        blob = torch.load(str(WEIGHTS), map_location="cpu", weights_only=True)
        m = Apollo(**blob["config"])
        m.load_state_dict(blob["state_dict"])
        _MODEL = m.eval()
        torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))   # leave one core for the window
    return _MODEL


def _run(x: np.ndarray) -> np.ndarray:
    import torch
    with torch.inference_mode():
        a = torch.from_numpy(np.ascontiguousarray(x.T, dtype=np.float32)).unsqueeze(0)
        y = model()(a).squeeze(0).numpy().T
    return y[: len(x)]


def _resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to:
        return x
    from math import gcd

    from scipy import signal
    g = gcd(sr_from, sr_to)
    return signal.resample_poly(x, sr_to // g, sr_from // g, axis=0).astype(np.float32)


def keep_below(x: np.ndarray, restored: np.ndarray, sr: int, cutoff_hz: float) -> np.ndarray:
    """Original below cutoff_hz, restored above it."""
    from scipy import signal
    fc = min(max(cutoff_hz - 300.0, 2000.0), sr / 2 * 0.95)
    sos = signal.butter(8, fc, "highpass", fs=sr, output="sos")
    return (x + signal.sosfiltfilt(sos, restored.astype(np.float64) - x, axis=0)).astype(np.float32)


def upscale(x: np.ndarray, sr: int, progress=None, run=None, cutoff_khz: float | None = None) -> np.ndarray:
    """cutoff_khz: where the original stops (measured when not given)."""
    run = run or _run
    if cutoff_khz is None:
        from .audio import cutoff_khz as measure
        cutoff_khz = measure(x, sr)
    mono_in = x.shape[1] == 1
    edge = min(len(x) - 1, sr // 10)                            # mirrored edges: no resampling ringing at the ends
    xp = np.pad(x, ((edge, edge), (0, 0)), mode="reflect", reflect_type="odd") if edge > 0 else x
    y44 = _resample(np.repeat(xp, 2, axis=1) if mono_in else xp, sr, SR)
    n = len(y44)
    P, C, F = PIECE_S * SR, CONTEXT_S * SR, int(FADE_S * SR)
    acc = np.zeros_like(y44, dtype=np.float32)
    wsum = np.zeros(n, dtype=np.float32)
    starts = list(range(0, n, P))
    t0 = time.time()
    for k, s in enumerate(starts):
        a, b = max(0, s - F), min(n, s + P + F)                 # piece plus crossfade
        pa, pb = max(0, a - C), min(n, b + C)                   # plus context that is thrown away
        out = run(y44[pa:pb])
        if len(out) < pb - pa:
            out = np.pad(out, ((0, pb - pa - len(out)), (0, 0)))
        seg = out[a - pa: a - pa + (b - a)]
        w = np.ones(b - a, dtype=np.float32)
        if a > 0:
            r = min(2 * F, b - a)
            w[:r] = np.linspace(0, 1, r, dtype=np.float32)
        if b < n:
            r = min(2 * F, b - a)
            w[-r:] = np.minimum(w[-r:], np.linspace(1, 0, r, dtype=np.float32))
        acc[a:b] += seg * w[:, None]
        wsum[a:b] += w
        if progress:
            progress((k + 1) / len(starts), (time.time() - t0) / (k + 1) * (len(starts) - k - 1))
    y44 = acc / np.maximum(wsum, 1e-6)[:, None]
    y = _resample(y44, SR, sr)
    if len(y) != len(xp):
        y = y[: len(xp)] if len(y) > len(xp) else np.pad(y, ((0, len(xp) - len(y)), (0, 0)))
    y = y[edge: edge + len(x)]
    y = y.mean(axis=1, keepdims=True) if mono_in else y
    return keep_below(x.astype(np.float64), y, sr, cutoff_khz * 1000.0)
