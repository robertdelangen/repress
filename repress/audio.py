"""Reading and writing audio without moving it in time, and carrying every tag across.

Everything goes through ffmpeg/ffprobe (bundled with the app on Windows). The rule that matters
for DJs: the restored file must line up with the original to the sample, or the beatgrid and
cue points in Lexicon / rekordbox / Serato drift. After a lossy re-encode we measure the
alignment and correct it; if we cannot be sure, the original is left alone.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

EXTS = {".mp3", ".flac", ".wav", ".aif", ".aiff", ".m4a", ".ogg"}
MAX_SHIFT = 4096                       # samples; a larger offset means something is wrong
STAMP_KEY = "OPGEKNAPT"                # written into the tags of every restored file
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # no console window flashing on Windows


class AudioError(Exception):
    """A file that cannot be restored. `code` lets the window say it in the user's language."""

    def __init__(self, message: str, code: str = "other"):
        super().__init__(message)
        self.code = code


def _tool(name: str) -> str:
    """ffmpeg/ffprobe: next to the app (installer), in REPRESS_FFMPEG_DIR, or on PATH."""
    exe = name + (".exe" if os.name == "nt" else "")
    roots = [os.environ.get("REPRESS_FFMPEG_DIR"), getattr(sys, "_MEIPASS", None),
             os.path.dirname(sys.executable), os.path.dirname(os.path.abspath(__file__))]
    for r in roots:
        if r:
            for sub in ("", "ffmpeg", os.path.join("ffmpeg", "bin")):
                p = os.path.join(r, sub, exe)
                if os.path.isfile(p):
                    return p
    found = shutil.which(name)
    if not found:
        raise AudioError(f"{name} not found", "tool")
    return found


def _run(cmd: list[str], data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, input=data, capture_output=True, creationflags=_NO_WINDOW)


@dataclass
class Info:
    sr: int
    ch: int
    codec: str
    bits: int
    kbps: int
    seconds: float


def probe(path: Path) -> Info:
    r = _run([_tool("ffprobe"), "-v", "error", "-select_streams", "a:0", "-show_entries",
              "stream=sample_rate,channels,codec_name,bits_per_raw_sample,bits_per_sample,sample_fmt,bit_rate,duration",
              "-of", "json", str(path)])
    try:
        st = (json.loads(r.stdout or b"{}").get("streams") or [None])[0]
    except ValueError:
        st = None
    if r.returncode != 0 or not st:
        raise AudioError("no audio found in this file", "unreadable")
    bits = int(st.get("bits_per_raw_sample") or st.get("bits_per_sample") or 0)
    if not bits:
        fmt = st.get("sample_fmt") or ""
        bits = 24 if ("32" in fmt or "24" in fmt) else 16
    return Info(sr=int(st["sample_rate"]), ch=max(1, min(2, int(st.get("channels") or 2))),
                codec=st.get("codec_name") or "", bits=24 if bits > 16 else 16,
                kbps=round(int(st.get("bit_rate") or 0) / 1000), seconds=float(st.get("duration") or 0))


def decode(path: Path, sr: int, ch: int) -> np.ndarray:
    """float32 [frames, ch] at the file's own rate (no resampling: timing stays exact)."""
    r = _run([_tool("ffmpeg"), "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", str(ch),
              "-ar", str(sr), "-f", "f32le", "-"])
    if r.returncode != 0:
        raise AudioError("could not read audio: " + r.stderr.decode(errors="replace")[-300:], "unreadable")
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, ch).copy()


def has_xing(path: Path) -> bool:
    """Does the MP3 carry a Xing/Info/LAME header? Then ours gets one too, so every player
    (also ones that ignore gapless info, like many CDJs) plays both files with the same offset."""
    with open(path, "rb") as f:
        head = f.read(256 * 1024)
    return any(tag in head for tag in (b"Xing", b"Info", b"LAME"))


def encode(x: np.ndarray, info: Info, out_ext: str, dest: Path, xing: bool = True,
           meta_src: Path | None = None, mp3_kbps: int = 320) -> None:
    sr, ch, bits = info.sr, x.shape[1], info.bits
    args = {".mp3": ["-c:a", "libmp3lame", "-b:a", f"{mp3_kbps}k", "-write_xing", "1" if xing else "0"],
            ".flac": ["-c:a", "flac", "-sample_fmt", "s32" if bits > 16 else "s16"]
                     + (["-bits_per_raw_sample", "24"] if bits > 16 else []),
            ".wav": ["-c:a", "pcm_s24le" if bits > 16 else "pcm_s16le"],
            ".aif": ["-c:a", "pcm_s24be" if bits > 16 else "pcm_s16be", "-f", "aiff"],
            ".aiff": ["-c:a", "pcm_s24be" if bits > 16 else "pcm_s16be", "-f", "aiff"],
            ".ogg": ["-c:a", "libvorbis", "-q:a", "8"],
            ".m4a": (["-c:a", "alac"] if info.codec == "alac" else ["-c:a", "aac", "-b:a", "256k"]) + ["-f", "mp4"]}[out_ext]
    meta = ["-i", str(meta_src), "-map", "0:a", "-map_metadata", "1"] if meta_src else ["-map_metadata", "-1"]
    r = _run([_tool("ffmpeg"), "-nostdin", "-v", "error", "-y", "-f", "f32le", "-ar", str(sr), "-ac", str(ch), "-i", "-",
              *meta, *args, str(dest)], np.ascontiguousarray(x, dtype=np.float32).tobytes())
    if r.returncode != 0:
        raise AudioError("could not write audio: " + r.stderr.decode(errors="replace")[-300:], "write")


def lag_sure(ref: np.ndarray, new: np.ndarray, sr: int) -> tuple[int, float]:
    """(samples 'new' starts later than 'ref', certainty). Certainty = highest correlation peak divided
    by the next highest one more than 32 samples away; repetitive music (a loop, a pure tone) can make
    a wrong peak almost as high, and then we must not 'correct' anything."""
    n = min(len(ref), len(new))
    w = min(20 * sr, n // 2)
    if w < sr // 4:
        return 0, float("inf")
    a0 = max(0, n // 2 - w // 2)
    a = ref[a0:a0 + w].mean(axis=1)
    lo = max(0, a0 - MAX_SHIFT)
    b = new[lo:a0 + w + MAX_SHIFT].mean(axis=1)
    size = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    xc = np.fft.irfft(np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size)), size)[:len(b) - len(a) + 1]
    k = int(np.argmax(xc))
    rest = np.concatenate([xc[:max(0, k - 32)], xc[k + 33:]])
    sure = float(xc[k] / max(float(rest.max()) if len(rest) else 0.0, 1e-12))
    return k - (a0 - lo), sure


def shift(x: np.ndarray, k: int) -> np.ndarray:
    """k > 0: the encoded file came out k samples late, so start k samples earlier."""
    if k > 0:
        return np.concatenate([x[k:], np.zeros((k, x.shape[1]), x.dtype)])
    if k < 0:
        return np.concatenate([np.zeros((-k, x.shape[1]), x.dtype), x[:k]])
    return x


def write_aligned(x: np.ndarray, info: Info, src: Path, out_ext: str, tmp: Path) -> int:
    """Encode x so that what a player decodes lines up with x to the sample. Returns the correction."""
    xing = has_xing(src) if src.suffix.lower() == ".mp3" else True
    mp3_kbps = 320                           # re-encoding is lossy on lossy: give it all the room (and the restored highs)
    total, x0 = 0, x
    for _ in range(3):
        encode(x, info, out_ext, tmp, xing, meta_src=src, mp3_kbps=mp3_kbps)
        k, sure = lag_sure(x0, decode(tmp, info.sr, x0.shape[1]), info.sr)
        if k == 0:
            return total
        if sure < 1.5 or abs(total + k) > MAX_SHIFT:
            raise AudioError(f"timing could not be matched for certain ({k} samples); original left alone", "timing")
        total += k
        x = shift(x0, total)
    raise AudioError("timing could not be matched exactly; original left alone", "timing")


# ------------------------------------------------------------------ tags

def copy_tags(src: Path, dst: Path, stamp: str) -> None:
    """All tags of the original (cover art, key, DJ-software cue points included) plus a stamp."""
    import mutagen
    s_ext, d_ext = src.suffix.lower(), dst.suffix.lower()
    id3_like = (".mp3", ".aif", ".aiff", ".wav")
    if s_ext in id3_like and d_ext in id3_like:
        from mutagen import id3
        try:
            stags = id3.ID3(str(src)) if s_ext == ".mp3" else mutagen.File(str(src)).tags
        except id3.ID3NoHeaderError:
            stags = None
        frames = list(stags.values()) if stags is not None else []
        ver = stags.version[1] if stags is not None else 3
        if d_ext == ".mp3":
            t = id3.ID3()
            for fr in frames:
                t.add(fr)
            t.add(id3.TXXX(encoding=3, desc=STAMP_KEY, text=[stamp]))
            t.save(str(dst), v2_version=4 if ver >= 4 else 3)
        else:
            f = mutagen.File(str(dst))
            if f.tags is None:
                f.add_tags()
            for fr in frames:
                f.tags.add(fr)
            f.tags.add(id3.TXXX(encoding=3, desc=STAMP_KEY, text=[stamp]))
            f.save(v2_version=4 if ver >= 4 else 3)
        return
    if s_ext in (".flac", ".ogg") and d_ext == s_ext:
        s, d = mutagen.File(str(src)), mutagen.File(str(dst))
        if d.tags is None:
            d.add_tags()
        for k, v in (s.tags.items() if s.tags is not None else []):
            d.tags[k] = v
        for p in getattr(s, "pictures", []):
            d.add_picture(p)
        d.tags[STAMP_KEY] = [stamp]
        d.save()
        return
    if s_ext in id3_like and d_ext == ".flac":                   # WAV/AIFF saved as FLAC
        from mutagen.flac import FLAC, Picture
        stags = mutagen.File(str(src)).tags or {}
        d = FLAC(str(dst))
        names = {"TPE1": "artist", "TIT2": "title", "TALB": "album", "TDRC": "date", "TYER": "date", "TCON": "genre",
                 "TPUB": "label", "TBPM": "bpm", "TKEY": "initialkey", "TPE2": "albumartist", "TRCK": "tracknumber"}
        for key, fr in stags.items():
            name = names.get(key[:4])
            if name and getattr(fr, "text", None):
                d[name] = [str(t) for t in fr.text]
            elif key.startswith("COMM") and getattr(fr, "text", None):
                d["comment"] = [str(t) for t in fr.text]
            elif key.startswith("APIC"):
                p = Picture()
                p.type, p.mime, p.data = 3, fr.mime, fr.data
                d.add_picture(p)
        d[STAMP_KEY] = [stamp]
        d.save()
        return
    if s_ext == ".m4a" and d_ext == ".m4a":
        from mutagen.mp4 import MP4, MP4FreeForm
        s, d = MP4(str(src)), MP4(str(dst))
        if d.tags is None:
            d.add_tags()
        for k, v in (s.tags or {}).items():
            d.tags[k] = v
        d.tags["----:com.apple.iTunes:" + STAMP_KEY] = [MP4FreeForm(stamp.encode())]
        d.save()


def cutoff_khz(x: np.ndarray, sr: int) -> float:
    """Where real content in the top end stops. A 128 kbps MP3, a YouTube rip or a worn record
    stops early (a cliff in the spectrum); a good transfer runs on to 20 kHz."""
    mono = x.mean(axis=1)
    n, step = 8192, 4096
    win = np.hanning(n).astype(np.float32)
    acc, frames = np.zeros(n // 2 + 1), 0
    for frac in (0.3, 0.5, 0.7):
        s0 = int(max(0, len(mono) * frac - 4 * sr))
        seg_all = mono[s0: s0 + 8 * sr]
        for i in range(0, len(seg_all) - n, step):
            seg = seg_all[i: i + n]
            if float(np.abs(seg).max()) >= 1e-4:
                acc += np.abs(np.fft.rfft(seg * win)) ** 2
                frames += 1
    if not frames:
        return 0.0
    freqs = np.fft.rfftfreq(n, 1 / sr)
    db = np.convolve(10 * np.log10(acc / frames + 1e-20), np.ones(40) / 40, mode="same")
    ref = float(np.median(db[(freqs > 1000) & (freqs < 6000)]))
    for f in range(12000, min(21200, sr // 2 - 500), 100):
        lo, hi = db[(freqs > f - 500) & (freqs < f - 200)], db[(freqs > f + 200) & (freqs < f + 500)]
        if len(lo) and len(hi) and lo.mean() > ref - 50 and lo.mean() - hi.mean() > 25:
            return round(f / 1000, 1)
    above = freqs[(db > ref - 75) & (freqs > 8000)]
    return round(float(above.max()) / 1000, 1) if len(above) else 8.0
