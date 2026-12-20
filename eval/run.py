#!/usr/bin/env python3
"""ProofBench — measure how well Proof's visual-regression detection works.

Two stages, both reported:
  1. MEASURE stage (free, offline): does pdiff separate regressions from
     noise? (This is the pre-filter that keeps false positives down.)
  2. MODEL stage (needs NEBIUS_API_KEY): does Nemotron 3.5 Super VL,
     shown only pairs above the noise floor, correctly classify them?

    python eval/gen_fixtures.py     # build cases
    python eval/run.py --measure    # offline metrics (no key)
    python eval/run.py --model      # live model metrics (uses Token Factory)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from proof.pdiff import compare  # noqa: E402

CASES = Path(__file__).resolve().parent / "cases"


def _load_cases() -> list[tuple[str, Path, dict]]:
    out = []
    for d in sorted(CASES.iterdir()):
        if (d / "expected.json").exists():
            out.append((d.name, d, json.loads((d / "expected.json").read_text())))
    return out


def measure_stage() -> tuple[int, int, int, int]:
    """Returns (tp, fp, tn, fn) for the pixel-diff pre-filter."""
    tp = fp = tn = fn = 0
    print(f"{'case':<16} {'measured':>10}  {'floor?':>7}  expected")
    print("-" * 56)
    for name, d, exp in _load_cases():
        stats = compare(d / "base.png", d / "head.png")
        predicted = stats.changed        # above floor → sent to model
        actual = bool(exp["regression"])
        tp += predicted and actual
        fp += predicted and not actual
        tn += not predicted and not actual
        fn += not predicted and actual
        mark = "✅" if predicted == actual else "❌"
        print(f"{name:<16} {stats.pct:>9.3f}%  {'SEND' if predicted else 'skip':>7}  "
              f"{'regression' if actual else 'clean':<10} {mark}")
    return tp, fp, tn, fn


def model_stage() -> None:
    from proof.config import Settings
    from proof.nebius import NebiusClient

    settings = Settings.from_env()
    settings.require_nebius()
    neb = NebiusClient(settings.nebius_api_key, settings.nebius_base_url,
                       settings.nebius_model)

    tp = fp = tn = fn = 0
    print(f"{'case':<16} {'verdict from model':<22} expected")
    print("-" * 56)
    for name, d, exp in _load_cases():
        stats = compare(d / "base.png", d / "head.png")
        if not stats.changed:
            predicted = False  # pre-filtered; model never sees it
            print(f"{name:<16} {'(below floor, skipped)':<22} "
                  f"{'regression' if exp['regression'] else 'clean'}")
        else:
            prompt = (
                "You are comparing a BASE and HEAD screenshot of a mobile "
                "app header. Respond with JSON: "
                '{"visual_regressions":[{"description":str,"confidence":float}]}. '
                f"Only report a regression if you can see a real visual "
                f"difference. Measurement: {stats.line()}"
            )
            result = neb.review(prompt, images=[d / "base.png", d / "head.png"])
            regs = result.get("visual_regressions") or []
            predicted = any(r.get("confidence", 0) >= 0.5 for r in regs)
            print(f"{name:<16} "
                  f"{('REGRESSION ' + str(round(regs[0].get('confidence', 0), 2))) if predicted else 'no regression':<22} "
                  f"{'regression' if exp['regression'] else 'clean'}")
        actual = bool(exp["regression"])
        tp += predicted and actual
        fp += predicted and not actual
        tn += not predicted and not actual
        fn += not predicted and actual

    _report(tp, fp, tn, fn, "MODEL STAGE (Nemotron 3.5 Super VL)")
    print(f"cost: {neb.usage.line()}")


def _report(tp: int, fp: int, tn: int, fn: int, title: str) -> None:
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    acc = (tp + tn) / max(1, tp + fp + tn + fn)
    print(f"\n== {title} ==")
    print(f"precision {prec:.0%}   recall {rec:.0%}   accuracy {acc:.0%}   "
          f"(tp={tp} fp={fp} tn={tn} fn={fn})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--measure", action="store_true", help="offline pre-filter metrics")
    ap.add_argument("--model", action="store_true", help="live model metrics")
    args = ap.parse_args()
    if not (args.measure or args.model):
        args.measure = args.model = True  # default: both

    if not CASES.exists() or not any(CASES.iterdir()):
        print("no cases — run: python eval/gen_fixtures.py")
        return 1

    if args.measure:
        tp, fp, tn, fn = measure_stage()
        _report(tp, fp, tn, fn, "MEASURE STAGE (pixel-diff pre-filter, offline)")
    if args.model:
        model_stage()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
