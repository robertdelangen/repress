"""Surface noise and hiss: a careful spectral noise reducer.

The noise print is measured in the quiet parts of the rip (lead-in groove, pauses, run-out), where
there is nothing but surface noise. Without such a part it is estimated from the quietest moments
in each frequency band while the music plays ('minimum statistics') and used more carefully. The reduction is a smoothed Wiener-style
gain with a floor: noise is turned down, never gated to silence, which keeps the air and room
of the recording and avoids 'underwater' artefacts. Low frequencies get only a little treatment
(that is where kicks and bass live). Centred STFT frames: zero latency. Worked in 20-second
pieces with generous margins, so a 25-minute side needs no more memory than a single.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage, signal

PRESETS = {               # (over-subtraction, floor in dB)
    "light": (1.2, -9.0),
    "medium": (1.8, -14.0),
    "strong": (2.6, -20.0),
}
CHUNK_S = 20
NFFT_441 = 2048          # ~46 ms: short enough that a hi-hat does not hold the hiss open around it
GAIN_SMOOTH = (3, 3)     # bins x frames: takes the edge off 'musical noise'


def _stft(x, sr, nfft, hop):
    return signal.stft(x, sr, window="hann", nperseg=nfft, noverlap=nfft - hop, boundary="even", padded=True)[2]


QUIET_DB = 15.0           # groove-noise frames sit at least this far under the track's typical level
MIN_QUIET_FRAMES = 12     # ~1 s of lead-in / run-out / pause is enough for an exact noise print
SMOOTH_FRAMES = 5         # minimum statistics: smooth ~0.45 s before taking the quiet end
LOW_PCT = 5.0


def _frames_power(col: np.ndarray, nfft: int) -> np.ndarray:
    n = len(col) // nfft
    w = np.hanning(nfft).astype(np.float32)
    frames = col[: n * nfft].reshape(n, nfft) * w
    return (np.abs(np.fft.rfft(frames, axis=1)) ** 2 / w.sum() ** 2).astype(np.float64)   # scipy stft scale


def quiet_frames(x: np.ndarray, nfft: int) -> np.ndarray:
    """Mask of non-overlapping frames that hold only groove noise (lead-in, run-out, pauses)."""
    mono = x.astype(np.float32).mean(axis=1) if x.ndim == 2 else x.astype(np.float32)
    n = len(mono) // nfft
    if n < 20:
        return np.zeros(0, bool)
    E = (mono[: n * nfft].reshape(n, nfft) ** 2).mean(axis=1)
    live = E > 1e-12
    if live.sum() < 20:
        return np.zeros(n, bool)
    floor = np.percentile(E[live], 1)
    # the groove-noise floor: within 6 dB of the quietest frames and well under the music
    return live & (E < floor * 10 ** 0.6) & (E < np.median(E[live]) * 10 ** (-QUIET_DB / 10))


def noise_print(col: np.ndarray, nfft: int, quiet: np.ndarray | None = None) -> tuple[np.ndarray | None, str]:
    """Per-bin noise power and where it came from: 'groove' (measured in the quiet parts: exact) or
    'estimated' (the quiet end of each band while music plays: minimum statistics, bias-corrected)."""
    P = _frames_power(col, nfft)
    if len(P) < 20:
        return None, ""
    if quiet is not None and quiet.sum() >= MIN_QUIET_FRAMES:
        return ndimage.uniform_filter1d(P[quiet[: len(P)]].mean(axis=0), 9), "groove"
    loud = P.sum(axis=1) > 1e-12
    if loud.sum() < 20:
        return None, ""
    from scipy.stats import gamma
    Ps = ndimage.uniform_filter1d(P[loud], SMOOTH_FRAMES, axis=0)
    bias = SMOOTH_FRAMES / gamma.ppf(LOW_PCT / 100, SMOOTH_FRAMES)       # noise power is chi-square: undo the low pick
    est = ndimage.uniform_filter1d(np.percentile(Ps, LOW_PCT, axis=0) * bias, 9)
    # Where music never pauses (a bass line, a pad) the quiet end is music, not noise. Surface noise
    # and hiss are smooth and no stronger down low than up high, so cap the print at the level of the
    # upper band, where music is sparse.
    freqs = np.fft.rfftfreq(nfft)              # cycles per sample; 0.07-0.2 = 3-9 kHz at 44.1 kHz
    upper = est[(freqs > 0.07) & (freqs < 0.2)]
    if len(upper):
        est = np.minimum(est, 2.0 * np.median(upper))
    return est, "estimated"


def denoise(x: np.ndarray, sr: int, strength: str = "light", progress=None) -> np.ndarray:
    alpha, floor_db = PRESETS[strength]
    floor = np.float32(10 ** (floor_db / 20))
    nfft = NFFT_441 if sr <= 50000 else 2 * NFFT_441
    hop = nfft // 4
    freqs = np.fft.rfftfreq(nfft, 1 / sr)
    weight = np.clip((np.log10(np.maximum(freqs, 1)) - np.log10(300)) / (np.log10(3000) - np.log10(300)), 0, 1)
    weight = (0.3 + 0.7 * weight).astype(np.float32)[:, None]
    n = x.shape[0]
    out = x.astype(np.float32).copy()
    margin = 4 * nfft
    step = CHUNK_S * sr
    total = x.shape[1] * max(1, -(-n // step))
    done = 0
    quiet = quiet_frames(x, nfft)
    for ch in range(x.shape[1]):
        col = x[:, ch].astype(np.float32)
        noise, source = noise_print(col, nfft, quiet)
        if noise is None:
            continue
        a_ch = alpha if source == "groove" else alpha * 0.7     # without a measured print: more careful
        noise = noise.astype(np.float32)[:, None]
        for a in range(0, n, step):
            b = min(n, a + step)
            pa, pb = max(0, a - margin), min(n, b + margin)
            X = _stft(col[pa:pb], sr, nfft, hop)
            P = (np.abs(X) ** 2).astype(np.float32)
            snr = P / (noise + 1e-30)
            gain = np.maximum(1 - a_ch * weight / np.maximum(snr, 1e-9), 0.0)
            gain = np.maximum(np.sqrt(gain), floor)
            gain = ndimage.uniform_filter(gain, size=GAIN_SMOOTH)
            gain = np.maximum(gain, floor)
            _, y = signal.istft(X * gain, sr, window="hann", nperseg=nfft, noverlap=nfft - hop, boundary=True)
            seg = y[a - pa: a - pa + (b - a)]
            out[a:a + len(seg), ch] = seg
            done += 1
            if progress:
                progress(done / total)
    return out
