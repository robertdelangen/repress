"""Command line: python -m repress [--best] [--master club|streaming] [--replace] files..."""
import argparse
import json
import sys

from .pipeline import Options, as_dict, process


def main(argv=None):
    ap = argparse.ArgumentParser(prog="repress", description="Restore vinyl rips without moving a beat.")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--best", action="store_true", help="best quality (AI top-end restore; slower)")
    ap.add_argument("--noise", default="light", choices=["off", "light", "medium", "strong"])
    ap.add_argument("--no-clicks", action="store_true")
    ap.add_argument("--hum", default="auto", choices=["auto", "50", "60", "off"])
    ap.add_argument("--no-highs", action="store_true")
    ap.add_argument("--master", default="off", choices=["off", "streaming", "club"])
    ap.add_argument("--replace", action="store_true", help="replace the file itself (original is backed up)")
    a = ap.parse_args(argv)
    opt = Options(quality="best" if a.best else "fast", clicks=not a.no_clicks, noise=a.noise, hum=a.hum,
                  highs=not a.no_highs, master=a.master, output="replace" if a.replace else "copy")
    bad = 0
    for f in a.files:
        r = process(f, opt, progress=lambda s, p, eta=None: print(f"\r{s:7s} {p * 100:5.1f}%", end="", file=sys.stderr))
        print(file=sys.stderr)
        print(json.dumps(as_dict(r), ensure_ascii=False))
        bad += not r.ok
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
