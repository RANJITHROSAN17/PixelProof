"""Full offline pipeline test: diff → executor → tests → screenshots →
pixel-measure → review render, with the Nebius call mocked.

Skipped automatically when playwright/chromium isn't installed.
Run explicitly:  python scripts/e2e_mock.py ../proof-demo-app
"""

import shutil
import subprocess
from pathlib import Path

import pytest

DEMO_APP = Path(__file__).resolve().parents[1].parent / "proof-demo-app"


def _playwright_ready() -> bool:
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401

        return True
    except ImportError:
        return False


pytestmark = pytest.mark.skipif(
    not _playwright_ready() or not DEMO_APP.exists(),
    reason="playwright or proof-demo-app not available",
)


class TestFullPipelineMocked:
    def test_e2e(self, tmp_path):
        from proof.config import Settings
        from proof.orchestrator import review_local

        # import the mock from scripts/
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from e2e_mock import MockNebius

        settings = Settings.from_env()
        # Fixture pair: the Acme page (ebbe268) vs its mobile-nav fix — a
        # styles.css-only change inside @media (max-width: 640px), so desktop
        # stays pixel-identical while mobile changes. `main` moved on to the
        # studio rewrite (a223856) and no longer forms a desktop-identical
        # pair with fix/mobile-nav.
        outcome = review_local(
            settings,
            DEMO_APP,
            base_ref="ebbe268",
            head_ref="fix/mobile-nav",
            runs_root=tmp_path,
            neb=MockNebius(),
            log=lambda m: None,
        )

        # artifacts
        assert (outcome.run_dir / "diff.patch").stat().st_size > 0
        assert (outcome.run_dir / "tests.log").exists()
        assert (outcome.run_dir / "review.md").exists()
        shots = list((outcome.run_dir / "shots").rglob("*.png"))
        assert len(shots) == 4  # base/head × desktop/mobile

        # tests on the broken branch are GREEN (that's the demo's punchline)
        assert "FAILED" not in (outcome.run_dir / "tests.log").read_text().splitlines()[0]

        # measured filtering: mobile changed → model; desktop unchanged → floor
        assert len(outcome.capture.pairs) == 1
        assert outcome.capture.pairs[0].viewport == "mobile"
        assert outcome.capture.pairs[0].stats and outcome.capture.pairs[0].stats.ratio > 0.05
        assert len(outcome.capture.unchanged) == 1
        assert outcome.capture.unchanged[0].viewport == "desktop"

        # review
        assert outcome.review["verdict"] == "request_changes"
        assert "18" in outcome.markdown or "%" in outcome.markdown
