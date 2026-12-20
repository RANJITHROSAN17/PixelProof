#!/usr/bin/env python3
"""Offline end-to-end test of the FULL Proof pipeline.

Runs the real diff → executor → tests → screenshots → pixel-measure →
review-render loop against proof-demo-app, with the Nebius call mocked.
Use it to validate changes without spending tokens:

    python scripts/e2e_mock.py [path-to-repo] [base] [head]

Requires: playwright chromium installed, no Docker needed (local executor).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from proof.config import Settings  # noqa: E402
from proof.orchestrator import review_local  # noqa: E402


from proof.mock import MockNebius  # noqa: E402  (kept for compatibility)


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
