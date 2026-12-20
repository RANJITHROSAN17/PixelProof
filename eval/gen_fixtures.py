#!/usr/bin/env python3
"""Generate synthetic screenshot-pair fixtures for ProofBench.

Pure PIL — no browser needed, deterministic, tiny files. Each case is a
BASE image, a HEAD image, and a label: is there a real visual regression?

    python eval/gen_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

CASES = Path(__file__).resolve().parent / "cases"
W, H = 390, 844


def _blank() -> Image.Image:
    img = Image.new("RGB", (W, H), (250, 250, 250))
    d = ImageDraw.Draw(img)
    # header bar
    d.rectangle([0, 0, W, 64], fill=(30, 60, 120))
    # logo block
    d.rectangle([12, 16, 150, 48], fill=(255, 255, 255))
    # nav blocks
    d.rectangle([170, 20, 230, 44], fill=(200, 210, 240))
    d.rectangle([240, 20, 300, 44], fill=(200, 210, 240))
    # hero
    d.rectangle([30, 120, 360, 150], fill=(15, 23, 42))
    d.rectangle([30, 170, 330, 190], fill=(100, 116, 139))
    # cards
    for i, y in enumerate((260, 420, 580)):
        d.rectangle([20, y, 370, y + 130], fill=(255, 255, 255),
                    outline=(226, 232, 240))
    return img


def _save(base: Image.Image, head: Image.Image, name: str, label: dict) -> None:
    d = CASES / name
    d.mkdir(parents=True, exist_ok=True)
    base.save(d / "base.png")
    head.save(d / "head.png")
    (d / "expected.json").write_text(json.dumps(label, indent=2), encoding="utf-8")


def main() -> None:
    CASES.mkdir(parents=True, exist_ok=True)

    # case 1: identical (no regression)
    b = _blank()
    _save(b, b.copy(), "identical", {"regression": False,
                                     "why": "same pixels, no visual change"})

    # case 2: nav overlaps logo (the classic mobile regression)
    b = _blank()
    h = _blank()
    d = ImageDraw.Draw(h)
    d.rectangle([0, 0, W, 64], fill=(30, 60, 120))
    d.rectangle([170, 16, 360, 48], fill=(240, 90, 90))   # nav crashes over logo
    _save(b, h, "nav_overlap", {"regression": True,
                                "viewport": "mobile",
                                "why": "nav renders on top of the logo"})

    # case 3: CTA button color change (low-severity but real)
    b = _blank()
    h = _blank()
    d = ImageDraw.Draw(h)
    d.rectangle([30, 640, 180, 690], fill=(220, 38, 38))  # red button appears
    _save(b, h, "cta_color", {"regression": True,
                              "viewport": "mobile",
                              "why": "primary CTA changed color to red"})

    # case 4: layout shift — cards moved down 40px
    b = _blank()
    h = _blank()
    d = ImageDraw.Draw(h)
    d.rectangle([0, 64, W, 104], fill=(250, 250, 250))     # taller header
    for y in (300, 460, 620):
        d.rectangle([20, y, 370, y + 130], fill=(255, 255, 255),
                    outline=(226, 232, 240))
    _save(b, h, "layout_shift", {"regression": True,
                                 "viewport": "mobile",
                                 "why": "cards shifted down 40px"})

    # case 5: sub-pixel antialiasing noise (NOT a regression)
    b = _blank()
    h = _blank()
    px = h.load()
    for x in range(30, 330):
        r, g, bl = px[x, 130]
        px[x, 130] = (min(255, r + 1), g, bl)  # +1 per channel < tolerance
    _save(b, h, "antialias_noise", {"regression": False,
                                    "why": "1-unit channel noise below tolerance"})

    print(f"wrote {len(list(CASES.iterdir()))} cases to {CASES}")


if __name__ == "__main__":
    main()
