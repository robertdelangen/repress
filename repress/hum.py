"""Hum (50/60 Hz mains and harmonics) and turntable rumble.

Hum is judged where it is heard: in the quiet parts of a rip (lead-in groove, breakdowns, the run-out
at the end). There the music is gone and mains hum is a steady sine that keeps its level and its
phase from second to second. A kick on a fixed tempo can be just as steady while it plays, but it is
not in the quiet parts; under loud music hum is masked anyway. When a rip has no quiet part, auto
mode leaves it alone; the user can still force 50 or 60 Hz.

Every filter runs forwards and backwards (zero phase): nothing shifts in time, the beatgrid stays put.
"""
from __future__ import annotations

from math import gcd

import numpy as np
from scipy import signal

RUMBLE_HZ = 16.0          # below hearing; vinyl rumble and arm resonance live here
RUMBLE_ORDER = 4          # steep: -57 dB at 7 Hz, nothing audible lost at 30 Hz
HUM_Q = 35.0              # notch width ~1.5 Hz at 50 Hz

DECIM_SR = 1000           # hum lives below 500 Hz: look at it at 1 kHz (40x less work)
QUIET_DB = 15.0           # a quiet second: its low end 15 dB under the track's typical low end
MIN_QUIET_S = 3           # need at least this many quiet seconds to judge
MIN_LEVEL_DB = -72.0      # a line quieter than this is inaudible
PROMINENT = 3.0           # steady line must be 3x (9.5 dB) above the steady spectrum around it
STEADY_CV = 0.5           # and keep its level from second to second (a fade-out does not)
FORCED_HARMONICS = 3      # forced 50/60 Hz: notch the fundamental and two harmonics


def _low(x: np.ndarray, sr: int) -> np.ndarray:
    mono = x.astype(np.float64).mean(axis=1) if x.ndim == 2 else x.astype(np.float64)
    g = gcd(int(sr), DECIM_SR)
    return signal.resample_poly(mono, DECIM_SR // g, int(sr) // g)


def quiet_seconds(low: np.ndarray) -> np.ndarray:
    """Indices of the 1-second blocks where the low end (40-400 Hz) is quiet."""
    K = len(low) // DECIM_SR
    if K < 4:
        return np.array([], int)
    sos = signal.butter(4, [40, 400], "bandpass", fs=DECIM_SR, output="sos")
    band = signal.sosfiltfilt(sos, low[: K * DECIM_SR]).reshape(K, DECIM_SR)
    rms = np.sqrt((band ** 2).mean(axis=1))
    live = rms[rms > 1e-7]
    if len(live) < 4:
        return np.array([], int)
    typical = np.median(live)
    return np.flatnonzero((rms > 1e-7) & (rms < typical * 10 ** (-QUIET_DB / 20)))


def _steady(blocks: np.ndarray, ks: np.ndarray, fs: np.ndarray) -> np.ndarray:
    """Per-block phasors [K, F] with the phase carried on in absolute time: a steady sine gives the
    same phasor in every block, wherever the blocks sit in the track."""
    n = blocks.shape[1]
    w = np.hanning(n)
    t = np.arange(n) / DECIM_SR
    X = (blocks * w) @ np.exp(-2j * np.pi * np.outer(t, fs))
    return X * np.exp(-2j * np.pi * np.outer(ks, fs)) * 2 / w.sum()


def _is_hum(blocks: np.ndarray, ks: np.ndarray, f0: float, floor: float) -> bool:
    fs = np.arange(f0 - 3, f0 + 3.001, 0.02)
    Z = _steady(blocks, ks, fs)
    coh = np.abs(Z.mean(axis=0))
    centre = np.abs(fs - f0) <= 0.12
    j = int(np.flatnonzero(centre)[np.argmax(coh[centre])])
    c = coh[j]
    if c < floor:
        return False
    around = coh[(np.abs(fs - f0) >= 0.6)]
    if c < PROMINENT * np.median(around):
        return False
    phase = Z[:, j].mean()
    level = np.real(Z[:, j] * np.conj(phase) / abs(phase))        # each second's share of the line
    return bool(level.std() / max(level.mean(), 1e-12) < STEADY_CV)


def find_hum(x: np.ndarray, sr: int) -> list[float]:
    """Frequencies to notch ([] when there is no audible hum)."""
    low = _low(x, sr)
    ks = quiet_seconds(low)
    if len(ks) < MIN_QUIET_S:
        return []
    ks = ks[:120]                                              # two minutes of quiet is plenty
    blocks = low[: (len(low) // DECIM_SR) * DECIM_SR].reshape(-1, DECIM_SR)[ks]
    floor = 10 ** (MIN_LEVEL_DB / 20)
    best: list[float] = []
    for base in (50.0, 60.0):
        lines = [k * base for k in range(1, 9)
                 if k * base < min(DECIM_SR / 2 - 20, sr / 2 - 100) and _is_hum(blocks, ks, k * base, floor)]
        if (base in lines or 2 * base in lines) and len(lines) > len(best):
            best = lines
    return best


def dehum(x: np.ndarray, sr: int, rumble: bool = True, mode: str = "auto") -> tuple[np.ndarray, list[float]]:
    """mode: 'auto' (only where found), '50' / '60' (forced), 'off' (rumble only).
    Returns (filtered, notched frequencies)."""
    y = x.astype(np.float64)
    if rumble:
        sos = signal.butter(RUMBLE_ORDER, RUMBLE_HZ, "highpass", fs=sr, output="sos")
        y = signal.sosfiltfilt(sos, y, axis=0)
    if mode == "auto":
        lines = find_hum(x, sr)
    elif mode in ("50", "60"):
        lines = [float(mode) * k for k in range(1, FORCED_HARMONICS + 1)]
    else:
        lines = []
    for f0 in lines:
        b, a = signal.iirnotch(f0, HUM_Q * f0 / 50.0, fs=sr)
        y = signal.filtfilt(b, a, y, axis=0)
    return y.astype(np.float32), lines
