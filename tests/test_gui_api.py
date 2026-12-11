"""The window's back end without a window: queue, run, compare server, undo."""
import json
import re
import time
import urllib.request

import pytest
from conftest import damage, music, rip, write

from repress.gui import app as gui


class FakeWindow:
    def __init__(self):
        self.events = []

    def evaluate_js(self, code):
        m = re.match(r'window\.app && app\.event\((".*?"), (.*)\)$', code, re.S)
        self.events.append((json.loads(m.group(1)), json.loads(m.group(2))))


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    a = gui.Api()
    a.attach(FakeWindow())
    return a


def wait_idle(api, timeout=120):
    t = time.time()
    while time.time() - t < timeout:
        if any(k == "idle" for k, _ in api._window.events):
            return
        time.sleep(0.1)
    raise AssertionError("never finished")


def test_settings_round_trip(api):
    first = api.init()
    assert first["options"]["quality"] == "fast" and first["lang"] in ("en", "nl")
    opt = dict(first["options"], quality="best", master="club")
    api.save_settings(opt, "nl")
    again = api.init()
    assert again["options"]["quality"] == "best" and again["options"]["master"] == "club" and again["lang"] == "nl"


def test_folders_expand_and_duplicates_are_skipped(api, tmp_path):
    d = tmp_path / "rips"
    (d / "sub").mkdir(parents=True)
    x = music(2)
    write(d / "a.mp3", x, ["-c:a", "libmp3lame"])
    write(d / "sub" / "b.flac", x, ["-c:a", "flac"])
    write(d / "a (restored).mp3", x, ["-c:a", "libmp3lame"])
    (d / "notes.txt").write_text("x")
    got = api.add_paths([str(d)])
    assert sorted(j["name"] for j in got) == ["a.mp3", "b.flac"]
    assert api.add_paths([str(d / "a.mp3")]) == []                 # already waiting


def test_run_compare_and_undo(api, tmp_path):
    y, _ = damage(rip(music(10), lead=2, out=2), hiss_db=-52)
    src = tmp_path / "track.mp3"
    write(src, y, ["-c:a", "libmp3lame", "-b:a", "320k"])
    other = tmp_path / "track2.flac"
    write(other, y, ["-c:a", "flac"])
    jobs = api.add_paths([str(src), str(other)])
    opt = api.init()["options"]
    opt.update(output="copy")
    assert api.start(opt)
    wait_idle(api)
    done = [p for k, p in api._window.events if k == "finished"]
    assert [p["status"] for p in done] == ["done", "done"]
    assert any(k == "progress" for k, _ in api._window.events)

    urls = api.compare(jobs[0]["id"])
    req = urllib.request.Request(urls["after"], headers={"Range": "bytes=0-99"})
    with urllib.request.urlopen(req) as r:
        assert r.status == 206 and len(r.read()) == 100
    with urllib.request.urlopen(urls["before"]) as r:
        assert r.read() == src.read_bytes()
    bad = urls["after"].split("?")[0] + "?t=nope"
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(bad)

    out = tmp_path / "track (restored).mp3"
    assert out.exists()
    monkey_trash = []
    gui_trash = __import__("send2trash")
    orig = gui_trash.send2trash
    gui_trash.send2trash = lambda p: (monkey_trash.append(p), __import__("os").remove(p))
    try:
        assert api.undo(jobs[0]["id"])
    finally:
        gui_trash.send2trash = orig
    assert not out.exists() and monkey_trash == [str(out)]


def test_replace_then_undo_brings_the_original_back(api, tmp_path):
    y, _ = damage(rip(music(8), lead=2, out=2), hiss_db=-52)
    src = tmp_path / "Music" / "track.flac"
    src.parent.mkdir()
    write(src, y, ["-c:a", "flac"])
    before = src.read_bytes()
    jobs = api.add_paths([str(src)])
    opt = api.init()["options"]
    opt.update(output="replace", backup_dir=str(tmp_path / "Backups"))
    api.start(opt)
    wait_idle(api)
    assert src.read_bytes() != before
    trash = __import__("send2trash")
    orig = trash.send2trash
    trash.send2trash = lambda p: __import__("os").remove(p)
    try:
        assert api.undo(jobs[0]["id"])
    finally:
        trash.send2trash = orig
    assert src.read_bytes() == before
    assert not any((tmp_path / "Backups").rglob("*.flac"))


def test_stop_leaves_the_file_alone(api, tmp_path):
    y, _ = damage(rip(music(20), lead=2, out=2), hiss_db=-52)
    src = tmp_path / "long.flac"
    write(src, y, ["-c:a", "flac"])
    api.add_paths([str(src)])
    opt = api.init()["options"]
    api.start(opt)
    time.sleep(0.5)
    api.stop()
    wait_idle(api)
    fin = [p for k, p in api._window.events if k == "finished"]
    assert fin and fin[0]["status"] in ("stopped", "done")
    if fin[0]["status"] == "stopped":
        assert sorted(p.name for p in tmp_path.iterdir() if p.is_file()) == ["long.flac"]


def test_a_second_start_hands_its_files_to_the_open_window(api, tmp_path):
    x = music(2)
    f = tmp_path / "late.mp3"
    write(f, x, ["-c:a", "libmp3lame"])
    got = []
    api._media.on_open = got.extend
    assert not gui.hand_over([])                 # nobody there yet: this start becomes the window
    gui.announce(api._media)
    assert gui.hand_over([str(f)])               # the next start hands over and ends
    assert got == [str(f)]
    gui.retire()
