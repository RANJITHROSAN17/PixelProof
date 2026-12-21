"""Roadmap R4: ProofBench published protocol + fine-tune runbook + exporter."""

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_protocol_and_runbook_docs_exist_and_cross_link():
    protocol = (REPO / "docs" / "proofbench.md").read_text(encoding="utf-8")
    runbook = (REPO / "docs" / "fine-tune-runbook.md").read_text(encoding="utf-8")
    assert "ProofBench" in protocol and "precision" in protocol
    assert "fine-tune-runbook.md" in protocol          # protocol → runbook
    assert "proofbench.md" in runbook                  # runbook → protocol
    assert "preemptible" in runbook
    # runbook must not invent VM prices — console is the source of truth
    assert "nebius.com/console" in runbook


def test_exporter_writes_labelled_sft_jsonl(tmp_path):
    out = tmp_path / "sft.jsonl"
    proc = subprocess.run(
        [sys.executable, str(REPO / "eval" / "export_sft.py"), "--out", str(out)],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 5  # the five published ProofBench cases
    regressions = 0
    for row in rows:
        assert [m["role"] for m in row["messages"]] == ["system", "user", "assistant"]
        assert "Measurement:" in row["messages"][1]["content"]
        assert len(row["images"]) == 2
        verdict = json.loads(row["messages"][2]["content"])
        assert isinstance(verdict["visual_regressions"], list)
        if verdict["visual_regressions"]:
            regressions += 1
            assert verdict["visual_regressions"][0]["confidence"] >= 0.5
    assert regressions == 3  # matches the published 3-regression dataset


def test_measure_stage_reproduces_published_numbers():
    proc = subprocess.run(
        [sys.executable, str(REPO / "eval" / "run.py"), "--measure"],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    out = proc.stdout
    assert "precision 100%" in out and "recall 100%" in out
    assert "tp=3 fp=0 tn=2 fn=0" in out


def test_readme_and_submission_cite_the_published_artifacts():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    submission = (REPO / "docs" / "submission.md").read_text(encoding="utf-8")
    assert "docs/proofbench.md" in readme or "proofbench.md" in readme
    assert "fine-tune-runbook" in readme or "fine-tune-runbook" in submission
