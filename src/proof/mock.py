"""Mock Nebius client for offline demos and tests.

Identical surface to NebiusClient.review() / .usage so the whole
pipeline runs without an API key: `proof demo --mock`.
"""

from __future__ import annotations

import re

from .nebius import UsageReport


class MockNebius:
    """Reads measured stats out of the prompt (proving the packet is
    intact) and returns a realistic structured review."""

    def __init__(self) -> None:
        self.usage = UsageReport(
            model="nvidia/Nemotron-3.5-Super-VL (MOCK — offline demo)"
        )
        self.usage.calls = 1
        self.usage.input_tokens = 4200
        self.usage.output_tokens = 650

    def review(self, prompt: str, images=None, max_tokens: int = 8192) -> dict:
        if not images:
            raise AssertionError("mock: no images reached the model packet")
        measured = re.findall(r"measured pixel change [^\]\n]+", prompt)
        mobile = next(
            (m for m in measured if "%" in m and "floor" not in m), "n/a"
        )
        has_change = "floor" not in mobile
        if not has_change:
            return {
                "verdict": "approve",
                "summary": (
                    "All captured pairs measured below the noise floor — "
                    "no measurable visual change, and the test suite passed."
                ),
                "issues": [],
                "visual_regressions": [],
                "tests_interpretation": "Test suite passed; no visual deltas.",
                "praise": ["Clean, focused diff"],
            }
        return {
            "verdict": "request_changes",
            "summary": (
                "Tests pass, but the screenshot evidence shows a visual "
                "regression invisible to the test suite."
            ),
            "issues": [
                {
                    "severity": "high",
                    "title": "Mobile header layout regressed",
                    "file": "styles.css",
                    "evidence": f"HEAD mobile screenshot: {mobile}",
                    "suggestion": "restore the stacked header at ≤640px "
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
                "not that the layout is correct. Exactly the class of bug "
                "screenshot evidence catches."
            ),
            "praise": ["Clear commit intent"],
        }

    def complete(self, prompt: str, max_tokens: int = 2048) -> str:
        return "PROOF_OK (mock)"
