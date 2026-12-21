#!/usr/bin/env python3
"""Export ProofBench cases as supervised fine-tuning JSONL.

Each case in eval/cases/ becomes one chat sample: the BASE/HEAD pair,
the production pixel measurement in the prompt, and the labelled verdict
(from expected.json) as the target. Used by docs/fine-tune-runbook.md §3.

    python eval/gen_fixtures.py
    python eval/export_sft.py --out data/proofbench_sft.jsonl

Offline — no browser, no model, no network.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from proof.pdiff import compare  # noqa: E402

CASES = Path(__file__).resolve().parent / "cases"

SYSTEM = (
    "You are a visual regression reviewer. "
    "Answer with JSON containing a visual_regressions array."
)


def sample_for_case(case_dir: Path) -> dict | None:
    label_path = case_dir / "expected.json"
    base = case_dir / "base.png"
    head = case_dir / "head.png"
    if not (label_path.exists() and base.exists() and head.exists()):
        return None
    label = json.loads(label_path.read_text(encoding="utf-8"))
    stats = compare(base, head)
    verdict = (
        json.dumps({
            "visual_regressions": [{
                "description": label.get("why", "visual change"),
                "confidence": 0.97,
            }]
        })
        if label.get("regression")
        else json.dumps({"visual_regressions": []})
    )
    return {
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": (
                "BASE and HEAD screenshots of a mobile app header. "
                f"Measurement: {stats.line()}. "
                "Is there a real visual regression? Respond with JSON."
            )},
            {"role": "assistant", "content": verdict},
        ],
        "images": [str(base), str(head)],
    }


def export(cases_dir: Path, out_path: Path) -> int:
    if not cases_dir.is_dir():
        print(f"no cases dir: {cases_dir} — run: python eval/gen_fixtures.py")
        return 1
    rows = []
    for case_dir in sorted(cases_dir.iterdir()):
        if not case_dir.is_dir():
            continue
        s = sample_for_case(case_dir)
        if s:
            rows.append(s)
    if not rows:
        print(f"no exportable cases in {cases_dir} — run: python eval/gen_fixtures.py")
        return 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} samples to {out_path}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cases", type=Path, default=CASES,
                    help="cases directory (default: eval/cases)")
    ap.add_argument("--out", type=Path, required=True,
                    help="output JSONL path")
    args = ap.parse_args()
    return export(args.cases, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
