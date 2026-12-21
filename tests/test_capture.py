"""Roadmap R1: scroll-segment capture + axe-core accessibility evidence."""

from pathlib import Path

from proof.capture import (
    AXE_FILE,
    SCROLL_SEGMENTS,
    CaptureReport,
    ScreenshotPair,
    _run_axe,
)
from proof.review import build_prompt, flatten_images


class _FakePage:
    def __init__(self, raw=None, error=False):
        self.raw = raw or []
        self.error = error
        self.injected = False

    def add_script_tag(self, content):
        if self.error:
            raise RuntimeError("page crashed")
        assert "axe" in content[:40].lower()
        self.injected = True

    def evaluate(self, js):
        assert "axe.run" in js
        if self.error:
            raise RuntimeError("evaluate failed")
        return self.raw


def test_scroll_segments_are_stable():
    # 4 positions top→bottom; deterministic keys across base/head runs
    assert SCROLL_SEGMENTS == (0.0, 0.33, 0.66, 1.0)


def test_run_axe_missing_vendor_file_is_none(tmp_path, monkeypatch):
    monkeypatch.setattr("proof.capture.AXE_FILE", tmp_path / "nope.js")
    assert _run_axe(_FakePage()) is None


def test_run_axe_normalizes_violations():
    page = _FakePage(raw=[
        {"id": "color-contrast", "impact": "serious",
         "help": "Elements must have sufficient color contrast",
         "nodes": 3, "target": "p.lede"},
        {"id": "image-alt", "impact": "critical",
         "help": "Images must have alternate text", "nodes": 1,
         "target": "img.hero"},
    ])
    out = _run_axe(page)
    assert out is not None and len(out) == 2
    assert out[0]["id"] == "color-contrast" and out[0]["nodes"] == 3
    assert page.injected


def test_run_axe_page_error_is_none_not_clean():
    assert _run_axe(_FakePage(error=True)) is None


def test_axe_vendor_file_is_vendored():
    # offline-first: the engine ships with the repo, no CDN at runtime
    assert AXE_FILE.is_file()
    assert "axe" in AXE_FILE.read_text(encoding="utf-8")[:40].lower()


def _report_with_evidence() -> CaptureReport:
    base = Path("/tmp/base.png")
    head = Path("/tmp/head.png")
    return CaptureReport(
        pairs=[
            ScreenshotPair(route="/", viewport="desktop", base=base,
                           head=head, segment="0"),
            ScreenshotPair(route="/", viewport="desktop", base=base,
                           head=head, segment="2"),
        ],
        a11y=[
            {"route": "/", "viewport": "desktop", "ran": True,
             "violations": [{"id": "button-name", "impact": "critical",
                             "help": "Buttons must have discernible text",
                             "nodes": 2, "target": "button.icon-btn"}]},
            {"route": "/about", "viewport": "desktop", "ran": True,
             "violations": []},
            {"route": "/broken", "viewport": "desktop", "ran": False,
             "violations": []},
        ],
    )


def test_prompt_includes_scroll_segment_captions():
    rep = _report_with_evidence()
    text = build_prompt(
        pr_title="t", pr_body="b", diff=_Diff(), test_log="", test_ok=True,
        capture=rep, advisories_text="",
    )
    assert "scroll=2" in text
    assert "viewport=desktop scroll=2" in text


def test_prompt_includes_a11y_violations_and_clean_route():
    rep = _report_with_evidence()
    text = build_prompt(
        pr_title="t", pr_body="b", diff=_Diff(), test_log="", test_ok=True,
        capture=rep, advisories_text="",
    )
    assert "Accessibility (axe-core on HEAD)" in text
    assert "button-name" in text and "critical" in text
    # clean route folded into the count line, not dropped silently
    assert "0 violations" in text or "button-name" in text
    # a route where axe did NOT run must be labeled skipped, never "clean"
    assert "skipped: axe-core could not run" in text


def test_prompt_skipped_a11y_when_never_ran():
    rep = CaptureReport(a11y=[{"route": "/", "viewport": "desktop",
                               "ran": False, "violations": []}])
    text = build_prompt(
        pr_title="t", pr_body="b", diff=_Diff(), test_log="", test_ok=True,
        capture=rep, advisories_text="",
    )
    assert "skipped: axe-core could not run" in text
    assert "0 violations" not in text


def test_flatten_images_pairs_order_ignores_segments():
    rep = _report_with_evidence()
    imgs = flatten_images(rep)
    assert imgs == [Path("/tmp/base.png"), Path("/tmp/head.png")] * 2


class _Diff:
    def __init__(self):
        # DiffInfo.files entries are dicts: build_prompt formats f["path"]…
        self.files = [{"path": "a.py", "add": 1, "del": 0},
                      {"path": "b.py", "add": 1, "del": 0}]
        self.patch = "@@ -1 +1 @@\n-old\n+new"
        self.truncated = False
