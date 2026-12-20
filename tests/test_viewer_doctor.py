"""Dashboard rendering + doctor checks (offline)."""

import json
from pathlib import Path

from PIL import Image

from proof.doctor import print_report, run_checks
from proof.viewer import latest_run, write_run_page


def _mk_run(root: Path) -> Path:
    run = root / "20261220-120000-abcd12"
    (run / "shots" / "base").mkdir(parents=True)
    (run / "shots" / "head").mkdir(parents=True)
    Image.new("RGB", (40, 40), (255, 0, 0)).save(run / "shots" / "base" / "root__mobile.png")
    Image.new("RGB", (40, 40), (0, 0, 255)).save(run / "shots" / "head" / "root__mobile.png")
    (run / "review.json").write_text(json.dumps({
        "verdict": "request_changes",
        "summary": "Mobile header regressed.",
        "issues": [{"severity": "high", "title": "Nav overlaps logo",
                    "file": "styles.css", "evidence": "18.25% change",
                    "suggestion": "stack header"}],
        "visual_regressions": [],
        "tests_interpretation": "tests green",
        "praise": [],
    }), encoding="utf-8")
    (run / "meta.json").write_text(json.dumps({
        "run_id": run.name,
        "title": "Local review: main → fix/mobile-nav",
        "base_label": "main@abc", "head_label": "fix/mobile-nav@def",
        "tests": {"ok": True, "exit_code": 0, "duration_s": 1.2},
        "diff": {"files": [{"path": "styles.css", "add": 16, "del": 4}],
                 "add": 16, "del": 4, "truncated": False},
        "capture": {"pairs": [{
            "route": "/", "viewport": "mobile",
            "base": "shots/base/root__mobile.png",
            "head": "shots/head/root__mobile.png",
            "ratio": 0.1825,
            "stats_line": "measured pixel change 18.25% of 40x40px",
        }], "unchanged": 1, "skipped_reason": ""},
        "usage": {"model": "nvidia/Nemotron-3.5-Super-VL",
                  "calls": 1, "input_tokens": 4200, "output_tokens": 650,
                  "estimated_cost_usd": 0.0045},
    }), encoding="utf-8")
    (run / "tests.log").write_text("OK", encoding="utf-8")
    (run / "diff.patch").write_text("diff --git a/styles.css b/styles.css", encoding="utf-8")
    return run


class TestViewer:
    def test_write_run_page(self, tmp_path):
        run = _mk_run(tmp_path)
        page = write_run_page(run)
        html = page.read_text(encoding="utf-8")
        assert "request changes" in html
        assert "Mobile header regressed" in html
        assert "18.25%" in html
        assert 'src="shots/base/root__mobile.png"' in html
        assert "Nemotron-3.5-Super-VL" in html
        assert "styles.css" in html

    def test_latest_run(self, tmp_path):
        run = _mk_run(tmp_path)
        assert latest_run(tmp_path) == run

    def test_latest_run_none(self, tmp_path):
        assert latest_run(tmp_path) is None


class TestDoctor:
    def test_checks_structure(self):
        checks = run_checks()
        names = [c.name for c in checks]
        assert any(n.startswith("python") for n in names)
        assert any("NEBIUS_API_KEY" in n for n in names)
        assert all(isinstance(c.ok, bool) for c in checks)

    def test_report_exit_code(self, capsys):
        checks = run_checks()
        rc = print_report(checks)
        out = capsys.readouterr().out
        assert "Proof doctor" in out
        assert "ready:" in out
        assert rc in (0, 1)
