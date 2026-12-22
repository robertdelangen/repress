"""One track from start to finish: read, clean, restore, master, write back without moving it in time."""
from __future__ import annotations

import datetime
import os
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import __version__, audio


@dataclass
class Options:
    quality: str = "fast"            # fast | best
    clicks: bool = True
    noise: str = "light"             # off | light | medium | strong   (surface noise / hiss)
    hum: str = "auto"                # auto | 50 | 60 | off   (mains hum; 'off' still removes sub-sonic rumble)
    highs: bool = True               # AI top-end restore (only in 'best', only when the track stops early)
    master: str = "off"              # off | streaming | club
    output: str = "copy"             # copy: 'Name (restored).ext' next to it | replace: same file, original backed up
    backup_dir: str = ""             # where originals go in 'replace' mode
    suffix: str = " (restored)"

    @property
    def sensitivity(self) -> float:
        return 0.6 if self.quality == "best" else 0.5


@dataclass
class Result:
    ok: bool
    file: str
    out: str = ""
    backup: str = ""
    error: str = ""
    error_code: str = ""             # missing | unsupported | short | unreadable | write | timing | backup | tool | disk | other
    seconds: float = 0
    clicks: int = 0
    hum_hz: list = field(default_factory=list)
    top_khz_before: float = 0
    highs_restored: bool = False
    lufs_before: float | None = None
    lufs_after: float | None = None
    shift: int = 0
    duration: float = 0              # seconds
    wave: list = field(default_factory=list)       # the restored track's outline, WAVE_POINTS peaks 0..1
    wave_rms: list = field(default_factory=list)   # ... and its loudness per slice (RMS), the body of the waveform
    clicks_at: list = field(default_factory=list)  # where clicks were repaired, as 0..1 of the length


WAVE_POINTS = 600


def outline(x: np.ndarray, points: int = WAVE_POINTS) -> tuple[list, list]:
    """Peak and RMS level per slice of the track (for the waveform in the window). A loud master
    has its peaks at the ceiling everywhere; the RMS still shows the kicks, breaks and fades."""
    mono = np.abs(x).max(axis=1) if x.ndim == 2 else np.abs(x)
    if len(mono) < points:
        v = [round(float(a), 3) for a in mono]
        return v, v
    edges = np.linspace(0, len(mono), points + 1).astype(int)
    peak = np.maximum.reduceat(mono, edges[:-1])
    sq = np.add.reduceat(mono.astype(np.float64) ** 2, edges[:-1]) / np.maximum(1, np.diff(edges))
    return [round(float(v), 3) for v in peak], [round(float(v), 3) for v in np.sqrt(sq)]


def _place(tmp: Path, dest: Path) -> None:
    """Copy next to the destination first, then swap it in: a crash or a full disk halfway never
    leaves a half-written track behind."""
    part = dest.with_name(dest.name + ".repress-part")
    try:
        shutil.copyfile(tmp, part)
        os.replace(part, dest)
    finally:
        if part.exists():
            part.unlink()


def default_backup_dir() -> Path:
    return Path.home() / "Music" / "Repress originals"


def backup_path(src: Path, root: Path) -> Path:
    """Mirror the original location under the backup folder (C:\\Music\\a.mp3 -> <root>\\C\\Music\\a.mp3).
    Kept outside the music folder on purpose: DJ software watching that folder must not import it twice."""
    drive, rest = os.path.splitdrive(str(src.resolve()))
    parts = [p for p in Path(rest).parts if p not in ("\\", "/")]
    b = root.joinpath(drive.rstrip(":\\/") or "root", *parts)
    if b.exists():
        b = b.with_name(f"{b.stem} ({datetime.datetime.now():%Y%m%d-%H%M%S}){b.suffix}")
    return b


def output_path(src: Path, opt: Options) -> Path:
    if opt.output == "replace":
        return src
    p = src.with_name(src.stem + opt.suffix + src.suffix)
    i = 2
    while p.exists():
        p = src.with_name(f"{src.stem}{opt.suffix} ({i}){src.suffix}")
        i += 1
    return p


STEPS = {"read": 4, "hum": 3, "clicks": 25, "noise": 12, "highs": 48, "master": 3, "write": 5}


class Progress:
    def __init__(self, cb, opt: Options):
        self.cb = cb or (lambda *a: None)
        active = ["read", "hum", "write"] + [s for s, on in (("clicks", opt.clicks),
                                                     ("noise", opt.noise != "off"),
                                                     ("highs", opt.highs and opt.quality == "best"),
                                                     ("master", opt.master != "off")) if on]
        self.weights = {s: STEPS[s] for s in active}
        self.total = sum(self.weights.values())
        self.done = 0.0

    def step(self, name: str, frac: float = 0.0, eta: float | None = None):
        before = sum(w for s, w in self.weights.items() if list(STEPS).index(s) < list(STEPS).index(name))
        self.cb(name, min(1.0, (before + self.weights.get(name, 0) * frac) / self.total), eta)


def process(path: str | Path, opt: Options, progress=None, on_wave=None) -> Result:
    """progress(step, fraction, eta_seconds); on_wave(peaks, rms) right after reading, for the window."""
    src = Path(path)
    t0 = time.time()
    res = Result(ok=False, file=str(src))
    pr = Progress(progress, opt)
    try:
        if not src.is_file():
            raise audio.AudioError("file not found", "missing")
        if src.suffix.lower() not in audio.EXTS:
            raise audio.AudioError(f"{src.suffix} files are not supported", "unsupported")
        pr.step("read")
        info = audio.probe(src)
        original = audio.decode(src, info.sr, info.ch)
        if len(original) < info.sr:
            raise audio.AudioError("this file is shorter than a second", "short")
        x = original
        res.duration = round(len(original) / info.sr, 2)
        if on_wave:
            on_wave(*outline(original))
        res.top_khz_before = audio.cutoff_khz(original, info.sr)     # measured on the untouched file
        pr.step("hum")
        from .hum import dehum
        x, res.hum_hz = dehum(x, info.sr, rumble=True, mode=opt.hum)
        if opt.clicks:
            from .declick import declick
            marks: list = []
            x, res.clicks = declick(x, info.sr, opt.sensitivity, progress=lambda f: pr.step("clicks", f), marks=marks)
            res.clicks_at = [round(m / len(x), 4) for m in marks[:5000]]
        if opt.noise != "off":
            from .denoise import denoise
            x = denoise(x, info.sr, opt.noise, progress=lambda f: pr.step("noise", f))
        if opt.highs and opt.quality == "best" and res.top_khz_before < 19.5:
            from .upscale import upscale
            x = upscale(x, info.sr, progress=lambda f, eta=None: pr.step("highs", f, eta), cutoff_khz=res.top_khz_before)
            res.highs_restored = True
        if opt.master != "off":
            pr.step("master")
            from .master import master
            x, res.lufs_before, res.lufs_after = master(x, info.sr, opt.master)
        else:
            peak = float(np.abs(x).max()) if len(x) else 0.0
            if peak > 0.999:                                    # repairs can add a hair of level: never clip
                x = x * (0.999 / peak)
        pr.step("write")
        res.wave, res.wave_rms = outline(x)
        dest = output_path(src, opt)
        with tempfile.TemporaryDirectory(prefix="repress-") as td:
            tmp = Path(td) / ("out" + src.suffix.lower())
            res.shift = audio.write_aligned(x.astype(np.float32), info, src, src.suffix.lower(), tmp)
            k, sure = audio.lag_sure(original, audio.decode(tmp, info.sr, info.ch), info.sr)
            if k != 0 and sure >= 1.5:
                raise audio.AudioError(f"result is {k} samples off the original; nothing written", "timing")
            stamp = f"{datetime.datetime.now():%Y-%m-%d %H:%M} Repress {__version__} ({opt.quality})"
            audio.copy_tags(src, tmp, stamp)
            if opt.output == "replace":
                b = backup_path(src, Path(opt.backup_dir) if opt.backup_dir else default_backup_dir())
                b.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, b)
                if b.stat().st_size != src.stat().st_size:
                    raise audio.AudioError("backup failed; original left alone", "backup")
                _place(tmp, src)                                # same name: DJ software keeps the track
                res.backup = str(b)
            else:
                _place(tmp, dest)
            res.out = str(dest)
        pr.step("write", 1.0)
        res.ok = True
    except Exception as e:  # noqa: BLE001  (one broken file must not stop the batch)
        res.error = (str(e).splitlines() or [type(e).__name__])[-1][:300]
        res.error_code = getattr(e, "code", None) or ("disk" if isinstance(e, OSError) else "other")
    res.seconds = round(time.time() - t0, 1)
    return res


def as_dict(r: Result) -> dict:
    return asdict(r)
