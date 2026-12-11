"""Clicks and crackle: grooveclean (MIT, github.com/Booyaka101/grooveclean).

A trained 1-D CNN marks each click to the sample; every marked span is rebuilt by least-squares
AR interpolation from the music around it. Everything that is not a click passes through bit for
bit, so timing and transients stay intact. Same block pipeline as grooveclean's own CLI, but on
arrays, so it also works on MP3/AAC transfers (which the grooveclean CLI refuses).
"""
from __future__ import annotations

import numpy as np

CORE_SECONDS = 61.0
OVERLAP_SECONDS = 1.0
MAX_WIDTH_MS = 20.0          # wider than this is a scratch/thump: left alone, not smeared

_DETECTOR = None


def detector():
    global _DETECTOR
    if _DETECTOR is None:
        from grooveclean import detect
        _DETECTOR = detect.Detector.load(device="cpu")
    return _DETECTOR


def _boundary(edge: int, found: list, limit: int, unrepaired: int) -> int:
    """Push a block boundary out of any repaired click that straddles it."""
    moved = True
    while moved:
        moved = False
        for starts, ends, methods in found:
            hit = (methods != unrepaired) & (starts < edge) & (ends > edge)
            if hit.any():
                edge = int(ends[hit].max())
                moved = True
    return min(edge, limit)


def declick(x: np.ndarray, sr: int, sensitivity: float = 0.5, progress=None) -> tuple[np.ndarray, int]:
    """x: float [frames, ch] in [-1, 1]. Returns (cleaned, number of clicks repaired)."""
    import torch
    from grooveclean import detect
    from grooveclean.repair import CONTEXT, UNREPAIRED, repair

    det = detector()
    frames, nch = x.shape
    hi, lo, gate = detect.thresholds(sensitivity, det.calibration.hi, det.calibration.lo)
    max_width = max(1, int(round(MAX_WIDTH_MS * 1e-3 * sr)))
    core = max(1, int(CORE_SECONDS * sr))
    overlap = max(CONTEXT + max_width + 1, int(OVERLAP_SECONDS * sr))
    out = np.empty_like(x)
    emitted, repaired = 0, 0
    while emitted < frames:
        pre_start = max(0, emitted - overlap)
        block_end = min(frames, emitted + core + overlap)
        data = x[pre_start:block_end].astype(np.float64)
        signal = np.ascontiguousarray(data.T)
        with torch.no_grad():
            prob = det.probabilities(torch.from_numpy(signal), sr).cpu().numpy()
        y = data.copy()
        found = []
        for ch in range(nch):
            starts, ends, _conf = detect.click_spans(prob[ch], signal[ch], sr, hi, lo, gate)
            methods = np.full(starts.size, UNREPAIRED, dtype=np.int8)
            if starts.size:
                fits = (ends - starts) <= max_width
                at_edge = (starts + pre_start < CONTEXT) | (ends + pre_start > frames - CONTEXT)
                column, done = repair(data[:, ch], starts[fits], ends[fits], device=det.device,
                                      force_cubic=at_edge[fits])
                y[:, ch] = column
                methods[fits] = done
            found.append((starts + pre_start, ends + pre_start, methods))
        stop = _boundary(min(frames, emitted + core), found, min(frames, block_end), UNREPAIRED)
        out[emitted:stop] = y[emitted - pre_start: stop - pre_start]
        for starts, _ends, methods in found:
            repaired += int(((methods != UNREPAIRED) & (starts >= emitted) & (starts < stop)).sum())
        emitted = stop
        if progress:
            progress(emitted / frames)
    return out.astype(np.float32), repaired
