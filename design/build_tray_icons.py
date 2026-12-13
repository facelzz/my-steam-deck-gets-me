#!/usr/bin/env python3
"""Draws the menu-bar icon's pictures from the addon icon (envs/nemo: PIL).

  on       the icon as it is            the app is on
  paused   grey and faint               the app is paused (or was quit)
  problem  the icon with a red mark     the app stopped by itself
Sizes 22-64 px for the menu bar (service/icons/<state>-<size>.png) and app-128.png for the app-menu entry.
Run: envs/nemo/bin/python design/build_tray_icons.py   (also writes design/tray_icons_preview.png to look at)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "service/icons"
SIZES = (22, 32, 48, 64)
BIG = 256


def paused(im):
    grey = ImageEnhance.Color(im).enhance(0.0)
    grey = ImageEnhance.Brightness(grey).enhance(0.85)
    r, g, b, a = grey.split()
    return Image.merge("RGBA", (r, g, b, a.point(lambda v: int(v * 0.55))))


def problem(im):
    out = im.copy()
    d = ImageDraw.Draw(out)
    r = int(BIG * 0.24)
    cx = cy = BIG - r - 2
    d.ellipse((cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6), fill=(255, 255, 255, 255))
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(214, 40, 40, 255))
    w = int(r * 0.15)
    d.rounded_rectangle((cx - w, cy - int(r * 0.68), cx + w, cy + int(r * 0.18)), radius=w // 2, fill=(255, 255, 255, 255))
    k = int(r * 0.19)
    d.ellipse((cx - k, cy + int(r * 0.52) - k, cx + k, cy + int(r * 0.52) + k), fill=(255, 255, 255, 255))
    return out


def main():
    src = Image.open(ROOT / "design/wheel_src/addon_icon.png").convert("RGBA").resize((BIG, BIG), Image.LANCZOS)
    states = {"on": src, "paused": paused(src), "problem": problem(src)}
    OUT.mkdir(exist_ok=True)
    for name, im in states.items():
        for s in SIZES:
            im.resize((s, s), Image.LANCZOS).save(OUT / f"{name}-{s}.png", optimize=True)
    src.resize((128, 128), Image.LANCZOS).save(OUT / "app-128.png", optimize=True)
    sheet = Image.new("RGBA", (40 + 3 * 300, 40 + BIG + 90), (42, 46, 50, 255))    # a dark panel, like KDE's
    for i, (name, im) in enumerate(states.items()):
        sheet.alpha_composite(im, (20 + i * 300, 20))
        for j, s in enumerate(SIZES):
            sheet.alpha_composite(im.resize((s, s), Image.LANCZOS), (20 + i * 300 + sum(SIZES[:j]) + 8 * j, BIG + 36))
    sheet.save(ROOT / "design/tray_icons_preview.png")
    print(f"{len(states) * len(SIZES) + 1} pictures in {OUT}")


if __name__ == "__main__":
    main()
