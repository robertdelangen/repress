import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SR = 44100


def music(seconds=30, seed=1, sr=SR, bpm=120.0, kick_hz=50.0):
    """Something music-like and non-repeating: a kick on every beat, a changing bass note,
    chords and hats made of filtered noise. Returns float32 [frames, 2].
    The default (120 BPM, kick tail exactly 50 Hz) is the worst case for hum detection: a perfectly
    steady 50 Hz line that is music, not hum."""
    beat = 60.0 / bpm
    from scipy.signal import butter, lfilter
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    x = np.zeros_like(t)
    for k in range(int(seconds / beat)):                   # kicks
        s = int(k * beat * sr + rng.integers(0, 200))
        e = min(len(t), s + int(0.25 * sr))
        tt = np.arange(e - s) / sr
        x[s:e] += 0.5 * np.sin(2 * np.pi * (kick_hz + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 9)
    notes = rng.choice([55, 61.7, 65.4, 73.4, 82.4], size=int(seconds) + 1)
    x += 0.15 * np.sin(2 * np.pi * notes[t.astype(int)] * t)
    b, a = butter(2, [300, 3000], "band", fs=sr)
    x += 0.08 * lfilter(b, a, rng.standard_normal(len(t))) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.13 * t))
    b, a = butter(2, 7000, "high", fs=sr)
    hats = lfilter(b, a, rng.standard_normal(len(t))) * ((t / beat * 2) % 1 < 0.05)
    x += 0.05 * hats
    b, a = butter(2, [300, 3000], "band", fs=sr)                      # a little stereo width in the mids
    st = np.stack([x, 0.92 * x + 0.03 * lfilter(b, a, rng.standard_normal(len(t)))], axis=1)
    return (st / np.abs(st).max() * 0.6).astype(np.float32)


def rip(x, lead=4.0, out=5.0, sr=SR):
    """The music as a vinyl rip: a few seconds of lead-in groove before and run-out after (silence
    here; damage() adds the groove noise and hum to it)."""
    return np.concatenate([np.zeros((int(lead * sr), x.shape[1]), x.dtype), x,
                           np.zeros((int(out * sr), x.shape[1]), x.dtype)])


def damage(x, sr=SR, seed=2, clicks=8, hiss_db=-48, hum=True):
    """Vinyl damage: clicks of 0.1-2 ms, crackle, surface hiss, mains hum, rumble. Returns (damaged, click positions)."""
    rng = np.random.default_rng(seed)
    y = x.astype(np.float64).copy()
    n = len(y)
    pos = np.sort(rng.choice(np.arange(sr, n - sr), int(clicks * n / sr), replace=False))
    for p in pos:                                           # sharp onset, short ringing decay: a stylus hitting dirt
        w = int(rng.integers(2, 40))
        tt = np.arange(w)
        shape = rng.uniform(0.2, 0.8) * rng.choice([-1, 1]) * np.exp(-tt / (w / 3 + 1)) * np.cos(2 * np.pi * tt / rng.uniform(3, 8))
        y[p:p + w, int(rng.integers(0, 2))] += shape
    hiss = rng.standard_normal(y.shape)
    y += 10 ** (hiss_db / 20) * hiss
    if hum:
        t = np.arange(n) / sr
        h = 0.004 * np.sin(2 * np.pi * 50 * t) + 0.002 * np.sin(2 * np.pi * 100 * t) + 0.001 * np.sin(2 * np.pi * 150 * t)
        y += np.stack([h, h], axis=1)
        y += 0.01 * np.stack([np.sin(2 * np.pi * 7 * t)] * 2, axis=1)
    return y.astype(np.float32), pos


def write(path, x, args, sr=SR, meta=True):
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", str(x.shape[1]), "-i", "-"]
    if meta:
        cmd += ["-metadata", "artist=Saturne", "-metadata", "title=Gyrus"]
    subprocess.run(cmd + args + [str(path)], input=np.ascontiguousarray(x).tobytes(), check=True)


@pytest.fixture
def clean_music():
    return music()
