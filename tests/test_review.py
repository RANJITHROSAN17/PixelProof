"""Tests for JSON extraction and markdown rendering — no network needed."""

import json

import pytest

from proof.review import build_prompt, render_markdown
from proof.nebius import parse_json_block
from proof.repo import DiffInfo
from proof.capture import CaptureReport


# ------------------------------------------------------------------ #
class TestParseJsonBlock:
    def test_clean_json(self):
        assert parse_json_block('{"a": 1}') == {"a": 1}

    def test_fenced_json(self):
        text = '```json\n{"verdict": "approve"}\n```'
        assert parse_json_block(text)["verdict"] == "approve"

    def test_fenced_without_language(self):
        text = '```\n{"verdict": "comment"}\n```'
        assert parse_json_block(text)["verdict"] == "comment"

    def test_json_with_leading_prose(self):
        text = 'Here is my review:\n{"verdict": "request_changes"}\nThanks!'
        assert parse_json_block(text)["verdict"] == "request_changes"

    def test_nested_object(self):
        payload = {"issues": [{"severity": "high", "title": "x"}]}
        assert parse_json_block(json.dumps(payload)) == payload

    def test_garbage_raises(self):
        with pytest.raises(ValueError):
            parse_json_block("no json here")


# ------------------------------------------------------------------ #
SAMPLE_RESULT = {
    "verdict": "request_changes",
    "summary": "Header breaks on mobile after the CSS change.",
    "issues": [
        {
            "severity": "high",
            "title": "Nav overflows on 390px viewport",
            "file": "src/Header.css",
            "evidence": "HEAD screenshot shows clipped menu items",
            "suggestion": "wrap nav links with flex-wrap",
        }
    ],
    "visual_regressions": [
        {
            "route": "/",
            "viewport": "mobile",
            "description": "logo overlaps hamburger button",
            "severity": "high",
            "confidence": 0.92,
        }
    ],
    "tests_interpretation": "All tests passed; regression is visual only.",
    "praise": ["Clean extraction of the nav component"],
}


class TestRenderMarkdown:
    def test_contains_verdict_and_summary(self):
        md = render_markdown(SAMPLE_RESULT)
        assert "requests changes" in md
        assert "Header breaks on mobile" in md

    def test_contains_issues_and_evidence(self):
        md = render_markdown(SAMPLE_RESULT)
        assert "Nav overflows" in md
        assert "flex-wrap" in md

    def test_contains_visual_regressions(self):
        md = render_markdown(SAMPLE_RESULT)
        assert "Visual regressions" in md
        assert "hamburger" in md

    def test_footer_mentions_nebius(self):
        md = render_markdown(SAMPLE_RESULT, usage_line="nvidia/Nemotron-3.5-Super-VL: 1 call")
        assert "Nemotron-3.5-Super-VL" in md

    def test_empty_result_does_not_crash(self):
        md = render_markdown({})
        assert "Proof" in md


# ------------------------------------------------------------------ #
class TestBuildPrompt:
    def _diff(self):
        return DiffInfo(
            patch="diff --git a/x.py b/x.py\n+print('hi')",
            files=[{"path": "x.py", "add": 1, "del": 0, "binary": False}],
        )

    def test_prompt_includes_diff_and_tests(self):
        p = build_prompt(
            "Add feature", "does a thing", self._diff(),
            "all good", True, CaptureReport(skipped_reason="no dev"),
        )
        assert "Add feature" in p
        assert "+print('hi')" in p
        assert "PASSED" in p
        assert "JSON" in p

    def test_prompt_includes_pair_captions_when_shots_exist(self, tmp_path):
        from proof.capture import CaptureReport, ScreenshotPair

        base = tmp_path / "b.png"
        head = tmp_path / "h.png"
        base.write_bytes(b"x")
        head.write_bytes(b"x")
        cap = CaptureReport(
            pairs=[ScreenshotPair(route="/", viewport="desktop", base=base, head=head)]
        )
        p = build_prompt("t", "", self._diff(), "", True, cap)
        assert "BASE" in p and "HEAD" in p
        assert "route=/" in p
