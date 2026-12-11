"""Draws the app icon (a record in the machine's green with the amber lamp as its label).
python tools/make_icon.py  ->  packaging/repress.ico + repress/gui/web/icon.png"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
S = 1024


def draw() -> Image.Image:
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = S / 2
    r = S * 0.47
    d.ellipse([c - r, c - r, c + r, c + r], fill=(46, 59, 54, 255))
    for k, rr in enumerate(range(int(r * 0.93), int(r * 0.42), -int(S * 0.022))):   # grooves
        col = (64, 80, 73, 255) if k % 2 else (56, 70, 64, 255)
        d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=col, width=max(2, S // 170))
    lr = r * 0.34
    d.ellipse([c - lr, c - lr, c + lr, c + lr], fill=(242, 169, 59, 255))            # label: the lamp
    hr = r * 0.05
    d.ellipse([c - hr, c - hr, c + hr, c + hr], fill=(46, 59, 54, 255))              # spindle hole
    return im


if __name__ == "__main__":
    big = draw()
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    big.resize((256, 256), Image.LANCZOS).save(ROOT / "packaging" / "repress.ico", sizes=[(s, s) for s in sizes])
    big.resize((128, 128), Image.LANCZOS).save(ROOT / "repress" / "gui" / "web" / "icon.png")
    print("ok")
