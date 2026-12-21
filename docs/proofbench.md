# ProofBench — published benchmark protocol

ProofBench measures how well Proof separates **real visual regressions**
from **rendering noise**, in two stages that are both reported:

| Stage | Needs | What it measures |
|---|---|---|
| **Measure** (pre-filter) | nothing — offline | does the pixel-diff (`src/proof/pdiff.py`, the exact code the product runs) send real regressions to the model and swallow noise? |
| **Model** | `NEBIUS_API_KEY` | does `nvidia/Nemotron-3.5-Super-VL` on Nebius Token Factory correctly classify the pairs that pass the pre-filter? |

Both stages share one confusion matrix (tp/fp/tn/fn) over the same cases,
so the numbers compose: the pipeline only ever *forwards* pairs above the
noise floor, and the model only judges those.

## Dataset

Deterministic, synthetic, regenerable — no network, no browser:

```bash
python eval/gen_fixtures.py   # pure PIL, writes eval/cases/<name>/{base,head,expected}.png|json
```

| Case | Base vs head | Label |
|---|---|---|
| `identical` | pixel-identical | clean |
| `antialias_noise` | sub-pixel antialiasing jitter (below noise floor) | clean |
| `cta_color` | CTA button colour change (2.340% pixels) | regression |
| `layout_shift` | cards moved down 40px (1.344%) | regression |
| `nav_overlap` | nav now overlaps the logo (3.308%) | regression |

3 regressions / 2 clean, all at the product's mobile viewport
(390×844). Percentages are what `pdiff.compare()` measures on the
generated pairs (reproduced below).

## Protocol

```bash
python eval/run.py --measure   # stage 1 — offline, no key
python eval/run.py --model     # stage 2 — live Token Factory call
python eval/run.py             # both stages
```

1. Every case is measured with the **production** `pdiff.compare()`.
2. Measure stage: `stats.changed` (above noise floor) = predicted
   regression; below floor = predicted clean.
3. Model stage: pairs below the floor are **never shown** to the model
   (pre-filter, same as production). Shown pairs get the pair + the
   measured ratio and must return `visual_regressions[].confidence ≥ 0.5`
   to count as a predicted regression.
4. Precision / recall / accuracy are computed from the shared matrix.

## Current results

Reproduced on this commit (`python eval/run.py --measure`):

```
antialias_noise      0.000%     skip  clean      ✅
cta_color            2.340%     SEND  regression ✅
identical            0.000%     skip  clean      ✅
layout_shift         1.344%     SEND  regression ✅
nav_overlap          3.308%     SEND  regression ✅

== MEASURE STAGE (pixel-diff pre-filter, offline) ==
precision 100%   recall 100%   accuracy 100%   (tp=3 fp=0 tn=2 fn=0)
```

The model stage prints the same table for the forwarded pairs plus the
Nebius usage line (model, tokens, estimated cost) — run it with your key
to see live numbers; nothing is cached or hard-coded.

## Scope and limitations (read before citing)

- **n = 5, synthetic.** The cases are PIL-rendered headers, not
  harvested production PRs. The 100%/100% is a *separation* result on
  this set, not a claim about real-world review quality.
- **One viewport.** Mobile 390×844 only (where regressions hide).
- **Model stage cost is per-run.** It is billed by Nebius Token Factory;
  the usage line in the output is the source of truth.

## Extension plan

1. Harvest the showcase repo's real catch (a measured **18.25%-pixel**
   mobile regression with tests green — see README results) into
   `eval/cases/` as a real-data case.
2. Grow the corpus with labelled PR screenshot pairs from the
   showcase's PR history; keep `gen_fixtures.py` for the controlled
   noise cases.
3. Release `eval/` as a standalone dataset once (2) has enough
   real-world cases to quote a non-synthetic number.

## Relation to the product

- Measure stage = production pre-filter: identical code path
  (`src/proof/pdiff.py`), identical floor semantics.
- Evidence caps (`MAX_MODEL_PAIRS`, `MAX_LOG_CHARS`) are the token
  budget this benchmark's model stage exercises.
- Fine-tuning experiment on this data:
  [`docs/fine-tune-runbook.md`](fine-tune-runbook.md).
