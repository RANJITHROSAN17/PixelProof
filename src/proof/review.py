"""Build the review packet, call Nemotron 3.5 Super VL, render the comment.

This is where the "sees it" half of Proof lives: the model receives the
unified diff, test output, AND the before/after screenshots, then returns
a strict JSON verdict.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .capture import CaptureReport, ScreenshotPair
from .nebius import NebiusClient
from .repo import DiffInfo

REVIEW_SCHEMA = """{
  "verdict": "approve | request_changes | comment",
  "summary": "2-3 sentence overall assessment a senior engineer would write",
  "issues": [
    {
      "severity": "high | medium | low",
      "title": "short imperative title",
      "file": "path/to/file.py (or empty if not file-specific)",
      "evidence": "what you observed — cite diff lines, test output, or screenshots",
      "suggestion": "concrete fix"
    }
  ],
  "visual_regressions": [
    {
      "route": "/",
      "viewport": "desktop",
      "description": "what changed visually between BASE and HEAD",
      "severity": "high | medium | low",
      "confidence": 0.0
    }
  ],
  "tests_interpretation": "what the test run proves or fails to prove",
  "praise": ["one thing the PR did well, if any"]
}"""

SYSTEM_STYLE = """You are Proof, a meticulous staff engineer reviewing a pull request.
You have three kinds of evidence, and you must ground every claim in one of them:
  1. the unified DIFF (text),
  2. the TEST RUN output (text),
  3. BEFORE/AFTER SCREENSHOTS (images labeled BASE then HEAD for each route/viewport).

Rules:
- Only report issues you can point to in the evidence. No speculation.
- A screenshot pair is labeled: image order is BASE (old) first, HEAD (new) second,
  with route and viewport in the caption line above each pair.
- Visual regressions require visible difference; if both look the same, do not invent one.
- Each pair carries a MEASURED pixel-change ratio computed before you saw it.
  Report regressions only from pairs with a real measured change, and describe
  what changed INSIDE the reported bounding box. Never contradict the measurement.
- If tests failed, interpret the failure in one paragraph — is it caused by this diff?
- Severity: high = breaks behavior/UI; medium = noticeable but usable; low = polish.
- Be concise. The summary must be understandable in 10 seconds.
- Respond with ONLY a JSON object matching the schema you are given."""


# Tail of the test log sent to the model — failures live at the end.
MAX_LOG_CHARS = 6000


def build_prompt(
    pr_title: str,
    pr_body: str,
    diff: DiffInfo,
    test_log: str,
    test_ok: bool,
    capture: CaptureReport,
    advisories_text: str = "",
) -> str:
    files_line = ", ".join(
        f"{f['path']} (+{f['add']}/-{f['del']})" for f in diff.files[:40]
    )
    log_text = test_log or "(no output)"
    if len(log_text) > MAX_LOG_CHARS:
        log_text = (
            log_text[-MAX_LOG_CHARS:]
            + f"\n…[log truncated — showing last {MAX_LOG_CHARS} chars]"
        )
    parts = [
        f"## Pull request\nTitle: {pr_title}\nDescription: {(pr_body or '(none)')[:1500]}",
        f"## Changed files ({len(diff.files)})\n{files_line or '(none)'}",
        f"## Unified diff{' (truncated)' if diff.truncated else ''}\n"
        "```diff\n" + (diff.patch or "(empty diff)") + "\n```",
        "## Test run\n"
        + ("PASSED (exit 0)\n" if test_ok else "FAILED (non-zero exit)\n")
        + "```\n"
        + log_text
        + "\n```",
    ]
    if capture.pairs:
        lines = []
        for i, p in enumerate(capture.pairs):
            measured = p.stats.line() if p.stats else "pixel measurement unavailable"
            seg = f" scroll={p.segment}" if p.segment != "0" else ""
            lines.append(
                f"Pair {i+1}: route={p.route} viewport={p.viewport}{seg} — "
                f"IMAGE order: BASE (old code), then HEAD (new code). "
                f"[{measured}]"
            )
        if capture.unchanged:
            lines.append(
                f"({len(capture.unchanged)} further pair(s) were captured but "
                "measured below the noise floor — visually identical, not shown)"
            )
        parts.append("## Screenshots (measured before send)\n" + "\n".join(lines))
    elif capture.skipped_reason:
        parts.append(f"## Screenshots\n(skipped: {capture.skipped_reason})")

    ran_entries = [e for e in capture.a11y if e.get("ran")]
    not_ran = [e for e in capture.a11y if not e.get("ran")]
    if ran_entries:
        vlines = []
        for entry in ran_entries:
            for v in entry["violations"]:
                vlines.append(
                    f"- {entry['route']}: [{v.get('impact') or 'n/a'}] "
                    f"{v.get('id')} — {v.get('help')} "
                    f"({v.get('nodes')} node(s), e.g. `{v.get('target')}`)"
                )
        clean = sum(
            1 for e in ran_entries if not e["violations"]
        )
        if vlines:
            tail = (
                f"\n({clean} of {len(ran_entries)} route render(s) had "
                "0 violations)" if clean else ""
            )
            parts.append(
                "## Accessibility (axe-core on HEAD)\n"
                + "\n".join(vlines) + tail
            )
        else:
            parts.append(
                "## Accessibility (axe-core on HEAD)\n"
                f"0 violations across {len(ran_entries)} route render(s)."
            )
    if not_ran:
        # never let a failed run masquerade as "0 violations"
        routes = ", ".join(sorted({e["route"] for e in not_ran}))
        parts.append(
            "## Accessibility (axe-core on HEAD)\n"
            f"(skipped: axe-core could not run on: {routes})"
        )

    if advisories_text:
        parts.append(advisories_text)

    parts.append(
        "Return your review as JSON matching exactly this schema:\n"
        + REVIEW_SCHEMA
    )
    return "\n\n".join(parts)


def flatten_images(capture: CaptureReport) -> list[Path]:
    """Ordered BASE/HEAD interleaved to match the prompt's pair captions."""
    out: list[Path] = []
    for p in capture.pairs:
        out += [p.base, p.head]
    return out


def run_review(
    neb: NebiusClient,
    pr_title: str,
    pr_body: str,
    diff: DiffInfo,
    test_log: str,
    test_ok: bool,
    capture: CaptureReport,
    advisories_text: str = "",
) -> dict[str, Any]:
    prompt = build_prompt(
        pr_title, pr_body, diff, test_log, test_ok, capture, advisories_text
    )
    images = flatten_images(capture)
    return neb.review(prompt, images=images)


# ---------------------------------------------------------------------- #
def render_markdown(result: dict[str, Any], usage_line: str = "") -> str:
    """GitHub-flavored markdown for the PR review comment."""
    verdict = (result.get("verdict") or "comment").lower()
    icon = {"approve": "✅", "request_changes": "⛔", "comment": "💬"}.get(
        verdict, "💬"
    )
    title = {
        "approve": "Proof approves this PR",
        "request_changes": "Proof requests changes",
        "comment": "Proof has notes",
    }.get(verdict, "Proof has notes")

    lines = [f"### {icon} {title}", "", result.get("summary", ""), ""]

    issues = result.get("issues") or []
    if issues:
        lines.append("#### Issues")
        sev_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}
        for issue in issues:
            sev = str(issue.get("severity", "low")).lower()
            loc = f" `{issue['file']}`" if issue.get("file") else ""
            lines.append(
                f"- {sev_icon.get(sev, '⚪')} **{issue.get('title', 'issue')}**"
                f" — {sev}{loc}"
            )
            if issue.get("evidence"):
                lines.append(f"  - Evidence: {issue['evidence']}")
            if issue.get("suggestion"):
                lines.append(f"  - Fix: {issue['suggestion']}")
        lines.append("")

    visuals = result.get("visual_regressions") or []
    if visuals:
        lines.append("#### 👀 Visual regressions")
        for v in visuals:
            conf = v.get("confidence")
            conf_s = f" (confidence {conf:.0%})" if isinstance(conf, (int, float)) else ""
            lines.append(
                f"- **{v.get('route', '?')}** · {v.get('viewport', '?')} — "
                f"{v.get('description', '')}{conf_s}"
            )
        lines.append("")

    if result.get("tests_interpretation"):
        lines += ["#### 🧪 Test run", result["tests_interpretation"], ""]

    adv = result.get("dependency_advisories") or []
    if adv:
        lines.append("#### 🔒 Dependency advisories (Tavily)")
        for a in adv:
            title = a.get("title", "")
            url = a.get("url", "")
            pkg = f"{a.get('package','')}@{a.get('version','')}"
            lines.append(
                f"- **{pkg}** — [{title}]({url})" if url
                else f"- **{pkg}** — {title}"
            )
        lines.append("")

    praise = result.get("praise") or []
    if praise:
        lines.append("#### 👍 What's good")
        lines += [f"- {p}" for p in praise]
        lines.append("")

    lines.append("---")
    footer = "_Proof · Nebius Token Factory · `nvidia/Nemotron-3.5-Super-VL`_"
    if usage_line:
        footer = f"_Proof · {usage_line}_"
    lines.append(footer)
    return "\n".join(lines)


def save_review(run_dir: Path, result: dict[str, Any], markdown: str) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "review.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (run_dir / "review.md").write_text(markdown, encoding="utf-8")
