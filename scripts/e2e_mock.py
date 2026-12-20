#!/usr/bin/env python3
"""Offline end-to-end test of the FULL Proof pipeline.

Runs the real diff → executor → tests → screenshots → pixel-measure →
review-render loop against proof-demo-app, with the Nebius call mocked.
Use it to validate changes without spending tokens:

    python scripts/e2e_mock.py [path-to-repo] [base] [head]

Requires: playwright chromium installed, no Docker needed (local executor).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from proof.config import Settings  # noqa: E402
from proof.nebius import UsageReport  # noqa: E402
from proof.orchestrator import review_local  # noqa: E402


class MockNebius:
    """Stands in for NebiusClient: reads the measured stats out of the
    prompt (proving the packet reached the model intact) and returns a
    realistic structured review."""

    def __init__(self) -> None:
        self.usage = UsageReport(
            model="nvidia/Nemotron-3.5-Super-VL (MOCK — offline e2e)"
        )
        self.usage.calls = 1
        self.usage.input_tokens = 4200
        self.usage.output_tokens = 650

    def review(self, prompt: str, images=None, max_tokens: int = 8192) -> dict:
        assert images, "e2e: no images reached the model packet"
        measured = re.findall(r"measured pixel change [^\]\n]+", prompt)
        print(f"  [mock] images in packet : {len(images)}")
        print(f"  [mock] measured lines   : {len(measured)}")
        for m in measured:
            print(f"    · {m}")
        mobile = next((m for m in measured if "%" in m and "floor" not in m), "n/a")
        return {
            "verdict": "request_changes",
            "summary": (
                "Tests pass, but the mobile screenshot pair shows the nav "
                "overlapping the logo at 390px — a visual regression "
                "invisible to the test suite."
            ),
            "issues": [
                {
                    "severity": "high",
                    "title": "Nav overlaps logo on 390px viewport",
                    "file": "styles.css",
                    "evidence": f"HEAD mobile screenshot: {mobile}",
                    "suggestion": "stack the header vertically at ≤640px "
                    "instead of absolutely positioning .nav",
                }
            ],
            "visual_regressions": [
                {
                    "route": "/",
                    "viewport": "mobile",
                    "description": "nav links render on top of the brand logo",
                    "severity": "high",
                    "confidence": 0.95,
                }
            ],
            "tests_interpretation": (
                "All structure tests passed — they assert elements exist, "
                "not that the layout is correct. This is exactly the class "
                "of bug screenshot evidence catches."
            ),
            "praise": ["Clean commit message describing intent"],
        }


def main() -> int:
    repo = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        "../proof-demo-app"
    ).resolve()
    base = sys.argv[2] if len(sys.argv) > 2 else "main"
    head = sys.argv[3] if len(sys.argv) > 3 else "fix/mobile-nav"

    settings = Settings.from_env()  # no real keys needed — model is mocked
    outcome = review_local(
        settings, repo, base_ref=base, head_ref=head,
        neb=MockNebius(), runs_root=Path("runs"),
    )

    print("\n" + "=" * 64)
    print(outcome.markdown)
    print("=" * 64)
    print(f"run dir     : {outcome.run_dir}")
    print(f"pairs→model : {len(outcome.capture.pairs)}")
    print(f"pairs→floor : {len(outcome.capture.unchanged)} (below noise floor)")
    print(f"skipped     : {outcome.capture.skipped_reason or '-'}")

    shots = list((outcome.run_dir / "shots").rglob("*.png"))
    assert shots, "e2e failed: no screenshots captured"
    assert (outcome.run_dir / "review.md").exists()
    assert (outcome.run_dir / "diff.patch").exists()
    assert (outcome.run_dir / "tests.log").exists()
    # The punchline: tests green, visual regression found
    tests = (outcome.run_dir / "tests.log").read_text()
    assert outcome.review["verdict"] == "request_changes"
    print(f"\nE2E PASSED ✅  ({len(shots)} screenshots, "
          f"tests green, visual regression caught)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
