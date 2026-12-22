"""A whole file: tags kept and stamped, not a sample out of time, originals safe."""
import hashlib
import json
import subprocess

import numpy as np
import pytest
from conftest import SR, damage, music, rip, write

from repress import audio
from repress.pipeline import Options, process


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


def tags(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(p)],
                         capture_output=True, text=True, check=True).stdout
    return {k.lower(): v for k, v in json.loads(out).get("format", {}).get("tags", {}).items()}


@pytest.fixture(scope="module")
def vinyl():
    y, pos = damage(rip(music(20), lead=3, out=3), hiss_db=-52)
    return y, pos


def check_same_timing(src, out):
    info = audio.probe(src)
    a, b = audio.decode(src, info.sr, info.ch), audio.decode(out, info.sr, info.ch)
    assert len(a) == len(b)
    k, sure = audio.lag_sure(a, b, info.sr)
    assert k == 0


@pytest.mark.parametrize("ext,args", [(".mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
                                      (".flac", ["-c:a", "flac"]),
                                      (".wav", ["-c:a", "pcm_s16le"]),
                                      (".m4a", ["-c:a", "aac", "-b:a", "256k"])])
def test_copy_next_to_the_original(tmp_path, vinyl, ext, args):
    src = tmp_path / f"Saturne - Gyrus{ext}"
    write(src, vinyl[0], args)
    before = md5(src)
    r = process(src, Options(quality="fast", noise="light"))
    assert r.ok, r.error
    out = tmp_path / f"Saturne - Gyrus (restored){ext}"
    assert r.out == str(out) and out.exists()
    assert md5(src) == before                                        # the original is never touched in copy mode
    t = tags(out)
    assert t.get("artist") == "Saturne" and t.get("title") == "Gyrus"
    assert any("repress" in v.lower() for v in t.values())          # stamp
    check_same_timing(src, out)
    assert r.clicks > 10
    again = process(src, Options(quality="fast", noise="off", clicks=False))
    assert again.out.endswith(f"Gyrus (restored) (2){ext}")


def test_replace_keeps_name_and_backs_up(tmp_path, vinyl):
    music_dir, backups = tmp_path / "Music", tmp_path / "Backups"
    music_dir.mkdir()
    src = music_dir / "track.mp3"
    write(src, vinyl[0], ["-c:a", "libmp3lame", "-b:a", "320k"])
    before = md5(src)
    r = process(src, Options(output="replace", backup_dir=str(backups), master="club"))
    assert r.ok, r.error
    assert r.out == str(src) and md5(src) != before
    from pathlib import Path
    b = Path(r.backup)
    assert b.exists() and md5(b) == before and backups in b.parents
    assert not any(p != src for p in music_dir.iterdir())             # nothing extra in the music folder
    assert abs(r.lufs_after - (-9.0)) < 1.0
    check_same_timing(b, src)


COVER = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                      "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")


def test_cover_art_and_the_window_data(tmp_path, vinyl):
    from mutagen import id3
    from mutagen.flac import FLAC, Picture
    mp3, flac = tmp_path / "a.mp3", tmp_path / "b.flac"
    write(mp3, vinyl[0], ["-c:a", "libmp3lame", "-b:a", "320k"])
    write(flac, vinyl[0], ["-c:a", "flac"])
    t = id3.ID3(str(mp3))
    t.add(id3.APIC(encoding=3, mime="image/png", type=3, desc="cover", data=COVER))
    t.add(id3.TKEY(encoding=3, text=["8A"]))
    t.save()
    f = FLAC(str(flac))
    pic = Picture()
    pic.type, pic.mime, pic.data = 3, "image/png", COVER
    f.add_picture(pic)
    f.save()
    waves = []
    for src in (mp3, flac):
        r = process(src, Options(noise="off"), on_wave=lambda w, rms: waves.append((w, rms)))
        assert r.ok, r.error
        out = tmp_path / r.out
        if src.suffix == ".mp3":
            o = id3.ID3(r.out)
            assert o.getall("APIC")[0].data == COVER and str(o["TKEY"]) == "8A"
        else:
            assert FLAC(r.out).pictures[0].data == COVER and len(FLAC(r.out).pictures) == 1
        assert len(r.wave) == 600 and max(r.wave) > 0.1
        assert len(r.wave_rms) == 600 and all(a <= b + 1e-3 for a, b in zip(r.wave_rms, r.wave))
        assert r.clicks_at and all(0 <= c < 1 for c in r.clicks_at) and len(r.clicks_at) == r.clicks
        assert abs(r.duration - 26.0) < 0.1
    assert len(waves) == 2 and len(waves[0][0]) == 600 and len(waves[0][1]) == 600
    assert not list(tmp_path.glob("*.repress-part"))


def test_hum_found_in_the_lead_in(tmp_path, vinyl):
    src = tmp_path / "hum.flac"
    write(src, vinyl[0], ["-c:a", "flac"])
    r = process(src, Options(clicks=False, noise="off"))
    assert r.ok and 50.0 in r.hum_hz


def test_a_broken_file_is_reported_not_written(tmp_path):
    src = tmp_path / "broken.mp3"
    src.write_bytes(b"this is not audio" * 100)
    r = process(src, Options())
    assert not r.ok and r.error
    assert sorted(p.name for p in tmp_path.iterdir()) == ["broken.mp3"]
    assert not process(tmp_path / "missing.mp3", Options()).ok
    other = tmp_path / "notes.txt"
    other.write_text("x")
    assert "not supported" in process(other, Options()).error
