"""Measured pixel-diff between BASE and HEAD screenshots.

This is Proof's false-positive killer and a core differentiator:
before the model *sees* a pair, we compute how much actually changed.
  * pairs below the noise floor never reach the model (cost ↓, FP ↓)
  * pairs above it arrive with a measured change ratio + bounding box,
    so the model's visual claim is grounded in arithmetic, not vibes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops

# A pixel counts as "changed" if any channel differs by more than this
# (absorbs PNG re-encode noise / antialiasing jitter).
PIXEL_TOLERANCE = 12

# Pairs changing less than this fraction of pixels are considered
# visually identical and are NOT sent to the model.
NOISE_FLOOR_RATIO = 0.0005  # 0.05 % of pixels


@dataclass(frozen=True)
class PDiffStats:
    ratio: float          # fraction of changed pixels, 0.0–1.0
    bbox: tuple[int, int, int, int] | None  # (l, t, r, b) in pixels
    width: int
    height: int

    @property
    def changed(self) -> bool:
        return self.ratio >= NOISE_FLOOR_RATIO

    @property
    def pct(self) -> float:
        return self.ratio * 100.0

    def line(self) -> str:
        if not self.changed:
            return f"measured pixel change {self.pct:.3f}% — below noise floor"
        l, t, r, b = self.bbox or (0, 0, self.width, self.height)
        return (
            f"measured pixel change {self.pct:.2f}% "
            f"of {self.width}×{self.height}px, "
            f"changed region bbox=({l},{t})–({r},{b})"
        )


def compare(base_path: Path, head_path: Path) -> PDiffStats:
    """Compare two screenshots; returns ratio + bounding box of changes."""
    with Image.open(base_path) as b, Image.open(head_path) as h:
        base = b.convert("RGB")
        head = h.convert("RGB")
        if base.size != head.size:
            # viewport mismatch is itself a finding — report full-canvas change
            return PDiffStats(
                ratio=1.0,
                bbox=(0, 0, max(base.size[0], head.size[0]), max(base.size[1], head.size[1])),
                width=head.size[0],
                height=head.size[1],
            )
        diff = ImageChops.difference(base, head)
        # threshold per channel → binary mask (per-band so `point` gets a
        # 256-entry LUT), then OR the channels together
        bands = [
            ch.point(lambda p: 255 if p > PIXEL_TOLERANCE else 0, mode="L")
            for ch in diff.split()
        ]
        mask = bands[0]
        for b in bands[1:]:
            mask = ImageChops.lighter(mask, b)
        bbox = mask.getbbox()
        changed_px = mask.histogram()[255]
        total = base.size[0] * base.size[1]
        ratio = changed_px / total if total else 0.0
        return PDiffStats(
            ratio=ratio,
            bbox=bbox,
            width=base.size[0],
            height=base.size[1],
        )
