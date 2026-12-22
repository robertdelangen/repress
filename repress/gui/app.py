"""The window: a queue of rips, a few settings, compare before/after, undo.

The page (web/index.html) talks to the Api class below through pywebview; progress goes the other
way through window.evaluate_js. Audio for the compare player is served by a small local web server
that only hands out files that are in the queue.
"""
from __future__ import annotations

import json
import locale
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, fields
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import __version__, audio
from ..pipeline import Options, Result, default_backup_dir, process

APP_NAME = "Repress"
WEB = Path(__file__).resolve().parent / "web"


def settings_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / APP_NAME / "settings.json"


def ui_language() -> str:
    try:
        if sys.platform == "win32":
            import ctypes
            lang = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "nl" if (lang & 0x3FF) == 0x13 else "en"            # LANG_DUTCH
        return "nl" if (locale.getlocale()[0] or "").lower().startswith("nl") else "en"
    except Exception:  # noqa: BLE001
        return "en"


class Stopped(Exception):
    pass


# ------------------------------------------------------------------ compare player audio

PLAYABLE = {".mp3": "audio/mpeg", ".flac": "audio/flac", ".wav": "audio/wav", ".m4a": "audio/mp4",
            ".ogg": "audio/ogg"}                                     # AIFF is not: served as WAV


class MediaServer:
    def __init__(self):
        self.files: dict[str, Path] = {}
        self.secret = ""
        self.on_open = None
        self.tmp = Path(tempfile.mkdtemp(prefix="repress-play-"))
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                """Another start of the app (right-click menu, a second double-click) hands its files over."""
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    body = json.loads(self.rfile.read(min(n, 1 << 20)) or b"{}")
                except ValueError:
                    body = {}
                if self.path != "/open" or not server.secret or body.get("secret") != server.secret:
                    self.send_error(403)
                    return
                if server.on_open:
                    server.on_open([str(p) for p in body.get("paths", [])])
                self.send_response(204)
                self.end_headers()

            def do_GET(self):
                token = parse_qs(urlparse(self.path).query).get("t", [""])[0]
                path = server.files.get(token)
                if not path or not path.is_file():
                    self.send_error(404)
                    return
                size = path.stat().st_size
                start, end = 0, size - 1
                rng = self.headers.get("Range", "")
                if rng.startswith("bytes="):
                    a, _, b = rng[6:].partition("-")
                    start = int(a) if a else max(0, size - int(b))
                    end = int(b) if a and b else size - 1
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                else:
                    self.send_response(200)
                self.send_header("Content-Type", PLAYABLE.get(path.suffix.lower(), "application/octet-stream"))
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(end - start + 1))
                self.end_headers()
                with path.open("rb") as f:
                    f.seek(start)
                    left = end - start + 1
                    try:
                        while left > 0:
                            chunk = f.read(min(1 << 16, left))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            left -= len(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, path: Path) -> str:
        path = Path(path)
        if path.suffix.lower() not in PLAYABLE:
            wav = self.tmp / (uuid.uuid4().hex + ".wav")
            r = audio._run([audio._tool("ffmpeg"), "-nostdin", "-v", "error", "-y", "-i", str(path), str(wav)])
            if r.returncode != 0:
                raise audio.AudioError("could not prepare this file for playback")
            path = wav
        token = uuid.uuid4().hex
        self.files[token] = path
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/a?t={token}"


# ------------------------------------------------------------------ api for the page

class Api:
    def __init__(self):
        self._window = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._jobs: dict[str, dict] = {}          # id -> {path, status, result}
        self._media = MediaServer()

    # -- setup
    def attach(self, window):
        self._window = window

    def init(self) -> dict:
        saved = {}
        try:
            saved = json.loads(settings_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        opt = asdict(Options())
        opt.update({k: v for k, v in saved.get("options", {}).items() if k in opt})
        if not opt["backup_dir"]:
            opt["backup_dir"] = str(default_backup_dir())
        from ..upscale import WEIGHTS
        return {"version": __version__, "name": APP_NAME, "lang": saved.get("lang") or ui_language(),
                "options": opt, "ai": WEIGHTS.exists(), "exts": sorted(audio.EXTS),
                "queued": self._argv_files()}

    def _argv_files(self) -> list[dict]:
        args = [a for a in sys.argv[1:] if not a.startswith("-")]
        return self.add_paths(args) if args else []

    def save_settings(self, options: dict, lang: str) -> None:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"options": options, "lang": lang}, indent=1), encoding="utf-8")

    # -- files in
    def add_paths(self, paths: list[str]) -> list[dict]:
        found: list[Path] = []
        for p in map(Path, paths or []):
            if p.is_dir():
                found += sorted(q for q in p.rglob("*") if q.suffix.lower() in audio.EXTS and q.is_file())
            elif p.is_file() and p.suffix.lower() in audio.EXTS:
                found.append(p)
        out = []
        with self._lock:
            known = {j["path"] for j in self._jobs.values() if j["status"] in ("waiting", "working")}
            for p in found:
                if str(p) in known or " (restored)" in p.stem:
                    continue
                jid = uuid.uuid4().hex[:10]
                self._jobs[jid] = {"path": str(p), "status": "waiting", "result": None}
                known.add(str(p))
                out.append({"id": jid, "path": str(p), "name": p.name, "folder": str(p.parent),
                            "size": p.stat().st_size})
        return out

    def pick_files(self) -> list[dict]:
        import webview
        kinds = ";".join(f"*{e}" for e in sorted(audio.EXTS))
        chosen = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                                 file_types=(f"Audio ({kinds})", "All files (*.*)"))
        return self.add_paths(list(chosen or []))

    def pick_folder(self) -> str:
        import webview
        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return chosen[0] if chosen else ""

    def remove(self, jid: str) -> None:
        with self._lock:
            if self._jobs.get(jid, {}).get("status") != "working":
                self._jobs.pop(jid, None)

    # -- run
    def start(self, options: dict) -> bool:
        if self._worker and self._worker.is_alive():
            return False
        opt = Options(**{f.name: options[f.name] for f in fields(Options) if f.name in options})
        self._stop.clear()
        self._worker = threading.Thread(target=self._run, args=(opt,), daemon=True)
        self._worker.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    def _push(self, kind: str, payload: dict) -> None:
        if self._window:
            try:
                self._window.evaluate_js(f"window.app && app.event({json.dumps(kind)}, {json.dumps(payload)})")
            except Exception:  # noqa: BLE001  (window closing: the work itself goes on)
                pass

    def _run(self, opt: Options) -> None:
        while not self._stop.is_set():
            with self._lock:
                jid = next((k for k, j in self._jobs.items() if j["status"] == "waiting"), None)
                if jid is None:
                    break
                job = self._jobs[jid]
                job["status"] = "working"
            last = [0.0]

            def progress(step, frac, eta=None, jid=jid):
                if self._stop.is_set() and step != "write":       # once saving has begun, finish it
                    raise Stopped()
                now = time.time()
                if now - last[0] > 0.15 or frac >= 1.0:
                    last[0] = now
                    self._push("progress", {"id": jid, "step": step, "frac": round(frac, 4),
                                            "eta": None if eta is None else round(eta)})

            self._push("progress", {"id": jid, "step": "read", "frac": 0.0, "eta": None})
            res = process(job["path"], opt, progress=progress,
                          on_wave=lambda w, r, jid=jid: self._push("wave", {"id": jid, "wave": w, "rms": r}))
            stopped = self._stop.is_set() and not res.ok
            job["status"] = "stopped" if stopped else ("done" if res.ok else "failed")
            job["result"] = res
            self._push("finished", {"id": jid, "status": job["status"], "result": asdict(res)})
        self._push("idle", {})

    # -- after
    def compare(self, jid: str) -> dict:
        job = self._jobs.get(jid)
        res: Result | None = job and job["result"]
        if not res or not res.ok:
            return {}
        before = Path(res.backup) if res.backup else Path(res.file)
        return {"before": self._media.url(before), "after": self._media.url(Path(res.out))}

    def reveal(self, path: str) -> None:
        p = Path(path)
        if sys.platform == "win32":
            subprocess.Popen(f'explorer /select,"{p}"')
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p.parent)])

    def undo(self, jid: str) -> bool:
        """Copy mode: the restored copy goes to the Recycle Bin. Replace mode: the original comes back
        from the backup, and the backup goes to the Recycle Bin."""
        from send2trash import send2trash
        job = self._jobs.get(jid)
        res: Result | None = job and job["result"]
        if not res or not res.ok:
            return False
        if res.backup:
            b = Path(res.backup)
            if not b.is_file():
                return False
            shutil.copy2(b, res.file)
            send2trash(str(b))
        else:
            out = Path(res.out)
            if out.is_file() and out != Path(res.file):
                send2trash(str(out))
        job["status"] = "undone"
        return True


# ------------------------------------------------------------------ one window

def _instance_file() -> Path:
    return settings_path().parent / "instance.json"


def hand_over(paths: list[str]) -> bool:
    """True when an open window took the files (then this start simply ends)."""
    import urllib.request
    f = _instance_file()
    lock = f.with_suffix(".lock")
    f.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + 8
    while time.time() < deadline:
        try:
            info = json.loads(f.read_text(encoding="utf-8"))
            req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/open", method="POST",
                                         data=json.dumps({"secret": info["secret"], "paths": paths}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=3):
                return True
        except (OSError, ValueError, KeyError):
            pass
        try:                                                    # nobody answered: become the window
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return False
        except FileExistsError:
            if time.time() - lock.stat().st_mtime > 20 and not f.exists():
                lock.unlink(missing_ok=True)                    # left over from a crash
            time.sleep(0.25)                                    # another start is opening the window right now
    lock.unlink(missing_ok=True)
    return False


def announce(media: MediaServer) -> None:
    media.secret = uuid.uuid4().hex
    f = _instance_file()
    f.write_text(json.dumps({"port": media.httpd.server_address[1], "secret": media.secret}), encoding="utf-8")
    f.with_suffix(".lock").unlink(missing_ok=True)


def retire() -> None:
    _instance_file().unlink(missing_ok=True)


# ------------------------------------------------------------------ start

def windows_dark() -> bool:
    """Windows set to dark apps? (The page follows it by itself; this only avoids a white flash.)"""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def main() -> None:
    import webview
    from webview.dom import DOMEventHandler

    paths = [a for a in sys.argv[1:] if not a.startswith("-")]
    if hand_over(paths):
        return
    api = Api()
    window = webview.create_window(APP_NAME, url=str(WEB / "index.html"), js_api=api,
                                   width=1120, height=760, min_size=(880, 580),
                                   background_color="#161D1A" if windows_dark() else "#DCE2DA")
    api.attach(window)

    def on_drop(e):
        files = e.get("dataTransfer", {}).get("files", [])
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        added = api.add_paths(paths)
        if added:
            api._push("added", {"files": added})

    def bind(win):
        doc = win.dom.document
        doc.events.dragover += DOMEventHandler(lambda e: None, True, True, debounce=200)
        doc.events.drop += DOMEventHandler(on_drop, True, True)

    def opened_elsewhere(more):
        added = api.add_paths(more)
        if added:
            api._push("added", {"files": added})
        try:
            window.restore()
            window.show()
        except Exception:  # noqa: BLE001
            pass

    api._media.on_open = opened_elsewhere
    announce(api._media)
    try:
        webview.start(bind, window, debug="--debug" in sys.argv)
    finally:
        retire()


if __name__ == "__main__":
    main()
