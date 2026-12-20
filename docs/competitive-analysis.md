# Competitive analysis — why Proof wins

*Researched December 2026. Sources: vendor docs/blogs, independent comparisons (Levelop, Sourcegraph, DEV, Taku).*

## The market has already proven the problem

Independent testing of AI reviewers shows the field's two open wounds:

| Tool | Catch rate | False positives | Price | Runs your app? | Shows visual evidence? | Open source? |
|---|---|---|---|---|---|---|
| **CodeRabbit** | ~44–46% of runtime bugs | ~15% | $24–72/dev/mo | Only via *Verify* (cloud, paid add-on) | Screenshots/recordings in Verify only | ❌ closed |
| **Greptile** | ~82% (own benchmark) | ~11 per run (high) | $30/seat + credits | Only via *TREX* e2e agent (paid credits) | Video of clicked flows (TREX) | ❌ closed |
| **Qodo (Merge)** | best F1 ~60% | ~25% | $30–38/user/mo | ❌ no execution | ❌ | PR-Agent core OSS, platform closed |
| **GitHub Copilot review** | baseline | baseline | bundled | ❌ | ❌ | ❌ closed |
| **Proof** | **evidence-bound: every claim traceable** | **measured pixel-diff pre-filter; ProofBench reports it** | **~$0.005/review, no seats** | ✅ always — install, test, boot, screenshot | ✅ BASE→HEAD pairs with measured % + bbox | ✅ MPL-2.0 (copyleft: no closed clones) |

## The three gaps Proof is built on

1. **Nobody outside expensive add-ons actually runs the code during review.**
   CodeRabbit *Verify* and Greptile *TREX* validate the thesis — execution-aware
   review is the future — but both are premium, closed, cloud-only features of
   seat-priced products. The default review (what everyone actually gets) is
   still diff-reading. **Proof makes execution the default, on your own machine
   or CI, for free.**

2. **No one shows their work with *measured* evidence.**
   Existing tools post LLM opinions (hence Greptile's ~11 false positives and
   Qodo's ~25%). Proof computes pixel-level measurements *before* the model
   sees a pair: pairs below the noise floor never reach the model (cost ↓),
   pairs above arrive with a change ratio + bounding box, and the system
   prompt forbids contradicting the measurement. Opinions are replaced with
   arithmetic + a screenshot anyone can verify by looking.

3. **No cost or evidence transparency.**
   Every Proof review footer prints: model, tokens in/out, dollar cost,
   elapsed time. Try getting that from a $48/seat SaaS.

## Where Proof deliberately does NOT compete

- **Cross-file semantic analysis** (Greptile's graph) — Proof cites the diff,
  tests, and pixels; deep call-graph reasoning is out of scope for v1.
- **Autofix commits** (CodeRabbit "Fix comments") — Proof suggests; agents
  that apply fixes are a natural v2 (and a reason for others to build on our
  open pipeline).
- **Enterprise SSO/audit** — irrelevant for the hackathon audience.

Honest limitation = credibility with judges (and keeps scope sane).

## Why the organiser's tech makes Proof *possible*, not decorative

- Text-only reviewers *cannot* catch visual regressions — no amount of diff
  reading tells you the logo now overlaps the nav. The differentiator is
  literally **Nemotron 3.5 Super VL's vision** on **Nebius Token Factory**.
  Remove Nebius and Proof collapses to "another diff reader."
  → Satisfies Parth rule #3 (organiser tech = hero) structurally, not rhetorically.
- Cost math works *because* Token Factory is per-token: a full evidence review
  (diff + logs + 2 screenshots) runs **<$0.01**. On seat-priced competitors the
  same workflow needs premium tiers.

## Demo narrative derived from this analysis

> "CodeRabbit Verify and Greptile TREX proved that running the code during
> review is the future — but they're closed, cloud-only, and expensive.
> Proof is the open-source version of that idea: it installs, tests, boots,
> and *screenshots* your PR, then lets Nemotron 3.5 Super VL on Nebius Token
> Factory judge the evidence. Tests green, UI broken — Proof catches it in
> one screenshot, for four-tenths of a cent."

This maps 1:1 to the judging criteria:
- **Technological implementation** → direct Token Factory API, multimodal
  review, sandboxed execution, measured evidence pipeline (28 tests + ProofBench).
- **Presentation & documentation** → 15-second hook (green tests + broken UI),
  live terminal, posted review with screenshots.
- **Potential impact** → review latency is every team's tax; false positives
  erode trust in AI reviewers; both are addressed concretely.
- **Quality of the idea** → execution + vision + arithmetic grounding is
  non-obvious; competitors validate the problem space.
