"""Pixel-diff measurement tests — fully synthetic, no network/docker."""

from pathlib import Path

from PIL import Image

from proof.pdiff import NOISE_FLOOR_RATIO, compare


def _page(path: Path, header_color=(30, 60, 120), w=390, h=844) -> Path:
    img = Image.new("RGB", (w, h), (250, 250, 250))
    for x in range(w):
        for y in range(60):
            img.putpixel((x, y), header_color)
    img.save(path)
    return path


def test_identical_images_zero_change(tmp_path):
    a = _page(tmp_path / "a.png")
    b = _page(tmp_path / "b.png")
    stats = compare(a, b)
    assert stats.ratio == 0.0
    assert not stats.changed


def test_single_region_change_detected(tmp_path):
    a = _page(tmp_path / "a.png")
    b = _page(tmp_path / "b.png")
    # paint a red box in HEAD (the "regression")
    img = Image.open(b)
    for x in range(10, 110):
        for y in range(10, 50):
            img.putpixel((x, y), (220, 30, 30))
    img.save(b)
    stats = compare(a, b)
    assert stats.changed
    assert stats.ratio > 0.005
    # bbox must contain the painted region
    l, t, r, bl = stats.bbox
    assert l <= 10 and t <= 10 and r >= 110 and bl >= 50


def test_noise_floor_filter(tmp_path):
    a = _page(tmp_path / "a.png")
    b = _page(tmp_path / "b.png")
    img = Image.open(b)
    img.putpixel((5, 700), (255, 0, 0))  # 1 pixel difference
    img.save(b)
    stats = compare(a, b)
    assert stats.ratio < NOISE_FLOOR_RATIO
    assert not stats.changed


def test_size_mismatch_is_full_change(tmp_path):
    a = _page(tmp_path / "a.png", w=390, h=844)
    b = _page(tmp_path / "b.png", w=391, h=844)
    stats = compare(a, b)
    assert stats.ratio == 1.0
    assert stats.changed


def test_stats_line_mentions_measurement(tmp_path):
    a = _page(tmp_path / "a.png")
    b = _page(tmp_path / "b.png")
    line = compare(a, b).line()
    assert "below noise floor" in line
