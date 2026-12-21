"""Test-log packet cap: bounded tokens, honest truncation marker."""
from proof.capture import CaptureReport
from proof.review import MAX_LOG_CHARS, build_prompt
from proof.repo import DiffInfo


def _prompt(log: str) -> str:
    return build_prompt(
        pr_title="t", pr_body="b", diff=DiffInfo(patch="diff --git a/x b/x"),
        test_log=log, test_ok=True, capture=CaptureReport(),
    )


def test_short_log_untouched():
    p = _prompt("all good")
    assert "all good" in p
    assert "log truncated" not in p


def test_long_log_capped_with_marker():
    log = "HEAD_MARKER\n" + ("x" * 30_000) + "\nTAIL_MARKER"
    p = _prompt(log)
    # tail survives (failures live at the end), head is gone, marker is honest
    assert "TAIL_MARKER" in p
    assert "HEAD_MARKER" not in p
    assert p.count("log truncated — showing last") == 1
    # the fenced log block itself is bounded
    fenced = p.split("## Test run")[1].split("```")[1]
    assert len(fenced) <= MAX_LOG_CHARS + 120
