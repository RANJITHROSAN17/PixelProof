# Devpost submission — draft material

*Copy-paste kit for https://nebiusaibuilderhackathon.devpost.com — fill placeholders `[...]`.*

---

## Project name

**Proof — the PR reviewer that runs your code and sees it**

## Short description (one line)

Open-source AI code review that installs, tests, boots and screenshots every pull request, then has NVIDIA Nemotron 3.5 Super VL judge diff + tests + before/after screenshots as measured evidence — ≈$0.002 per review, on Nebius Token Factory.

## Project description (full)

**What I built.**
Proof is an open-source (MPL-2.0, file-level copyleft — no closed duplicates allowed) review agent. When a PR opens — via GitHub Actions, a signature-verified webhook, or the CLI — Proof:

1. clones the base and head commits and computes the unified diff,
2. installs dependencies and runs the test suite for the PR head inside a sandbox (executor `auto`: Docker when available, local otherwise — `PROOF_EXECUTOR` pins it; a Nebius AI Cloud VM executor is on the roadmap),
3. boots the app and captures before/after screenshots of every configured route at desktop and mobile viewports,
4. **measures** each screenshot pair with a pixel-diff (change ratio + bounding box); pairs below the noise floor are filtered out before any model call,
5. sends the remaining evidence — diff, test log, measured pairs — to **NVIDIA Nemotron 3.5 Super VL** hosted on **Nebius Token Factory**,
6. posts a structured, evidence-grounded review back on the PR: verdict, issues with citations, visual regressions with measured percentages, embedded BASE→HEAD screenshots on the `proof-artifacts` branch, and a footer with the exact token usage and dollar cost of the review — plus the **`proof/visual-review` commit status** on the head SHA, so maintainers can require the check in branch protection and block merges on `request_changes`.

**Why.** AI reviewers read diffs but never run the code, so they structurally cannot see that a change broke the mobile layout while all tests stay green. Independent benchmarks show the resulting false-positive problem (Greptile ~11 findings/run, Qodo ~25%). Proof replaces opinion with evidence: every claim cites a diff line, a test result, or a measured screenshot difference a human can verify by looking.

**How it uses Nebius.**
- **Nebius Token Factory (required, core):** every inference call goes *directly* to `https://api.tokenfactory.nebius.com/v1/chat/completions` (OpenAI-compatible, `NEBIUS_API_KEY`), model **`nvidia/Nemotron-3.5-Super-VL`** (120B/12B active; vision + reasoning + tool use). Code: `src/proof/nebius.py`. No routers, no third-party providers.
- **Nebius AI Cloud (roadmap, documented):** `PROOF_SSH_*` config targets a preemptible VM as a remote sandbox executor (design in `docs/architecture.md`), making heavy test/screenshot workloads burstable.

**NVIDIA track (Nemotron 3.5 Super VL).** Model version `nvidia/Nemotron-3.5-Super-VL`, hosting provider **Nebius Token Factory** (public endpoint). Contribution is central, not decorative: the model's *vision* is the only way Proof can classify BASE/HEAD screenshot pairs — the demo shows it catching a mobile-only header overlap that the project's own test suite passes. Demonstrated in `src/proof/review.py`, `scripts/e2e_mock.py`, and the demo video.

**Results so far (offline harness, `eval/`).** ProofBench measure stage: **precision 100%, recall 100%** (3 TP / 0 FP / 2 TN / 0 FN) separating true visual regressions from antialiasing noise; full pipeline integration suite green (**95 tests**, zero network); the live showcase repo runs **22/22 green** and catches a real 18.25%-pixel mobile regression with tests green.

**Business model.** Free for individuals and public OSS; **$0.005 per review** for teams (cost-plus on real inference — our basis is ≈$0.002/review, printed in every review footer). No seats:10k reviews/month = $50 versus $1,440–4,320/year for a 5-person team on seat-priced incumbents that don't run your code.

**Open-intelligence contribution.** ProofBench (`eval/`) — a reproducible synthetic visual-regression benchmark with a published precision/recall protocol — plus the evidence-caps discipline (`MAX_MODEL_PAIRS`, `MAX_LOG_CHARS`, diff caps) as reusable review-pipeline hygiene. Published artifacts: protocol + dataset ([`docs/proofbench.md`](proofbench.md)) and the step-by-step fine-tune on **Nebius preemptible GPU VMs** ([`docs/fine-tune-runbook.md`](fine-tune-runbook.md)); the standalone-dataset release plan is the protocol's extension section.

## Try it

**Hosted, zero install (Live Mode):** open [ranjithrosan17.github.io/PixelProof](https://ranjithrosan17.github.io/PixelProof/) → **Connect GitHub** (one-click **OAuth device flow**, or PAT with `repo` scope — either way the token stays only in your browser and goes only to api.github.com) → **New review** → paste `https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3` → the UI dispatches a real GitHub Actions run, streams the job steps, renders the bot's posted review (verdict, issues with evidence, measured BASE/HEAD pairs, exact $ cost) and can post a human decision back to the PR.

```bash
git clone https://github.com/RANJITHROSAN17/PixelProof.git && cd PixelProof
pip install -e ".[dev]" && playwright install chromium
cp .env.example .env   # add NEBIUS_API_KEY from tokenfactory.nebius.com
proof smoke
python scripts/e2e_mock.py ../proof-demo-app    # full pipeline, model mocked
proof review-local ../proof-demo-app --base main --head fix/mobile-nav  # live model
```

## Partner technologies used

- [x] **Nebius Token Factory** — core inference (required)
- [x] **NVIDIA — Nemotron 3.5 Super VL** — review model (Best Use of NVIDIA track)
- [x] **Tavily** — **endpoints used: Search + Extract.** Changed dependencies are extracted from the unified diff and queried through the **Search endpoint** for CVEs/advisories; the strongest hits are then deepened with the **Extract endpoint** so the model cites the actual advisory page text instead of a search snippet. Findings render as a sourced "Dependency advisories" section and enter the model's evidence packet (`src/proof/advisories.py`). *Key configured (local `.env` + demo-repo Actions secret) and verified end-to-end: a real dependency diff returned live CVE/advisory findings; other repos just add their own `TAVILY_API_KEY` (Builder Program credits cover it).*
- [x] **Composio** — **toolkits/tools used: Slack toolkit (`SLACK_SEND_MESSAGE`) + GitHub toolkit (`GITHUB_CREATE_ISSUE`).** After each review the pipeline pushes the verdict to a connected Slack channel; with the repo variable `PROOF_FOLLOWUP_ISSUE=1` a `request_changes` verdict goes further and **creates a GitHub issue containing every finding with its evidence and suggested fix** — the review becomes tracked work, not a comment that scrolls away (`src/proof/notify.py`). Missing key/package/connected account → honest *skipped*, never a failed run. *Key in local `.env` + Actions + Dependabot secrets; SDK validated live.*

## Feedback questions (draft answers)

**How was your experience building with Nebius products?**
Token Factory was the smoothest hosted-inference onboarding of the hackathon: one API key, OpenAI-compatible client, model IDs resolvable from `/v1/models`, and multimodal calls worked on the first try. Pricing transparency in the catalog let me budget the whole project (<$1 in testing) before writing a line of code. The one gotcha worth documenting: reasoning models need a generous `max_tokens` or you get empty content with `finish_reason=length` — Proof handles this explicitly in `nebius.py`.

**What would you improve?**
A documented vision-specific quickstart (image payloads + JSON mode together) would have saved an hour of prompt-shape experimentation. Dedicated endpoints for VL models with tighter latency SLAs would matter for teams running Proof on every PR.

**Partner tech experience:** *(fill per track — NVIDIA model quality on screenshot comparison was strong; note confidence calibration observed in `eval/run.py --model`.)*

---

## Submission checklist (deadline 12 Mar 2027 01:30 IST)

- [x] Public GitHub repo, MPL-2.0 LICENSE visible in About
- [ ] README with setup + run instructions (✅ this repo)
- [ ] Working project (✅ — CLI/GitHub Actions/webhook)
- [ ] YouTube demo ≤ 3:00, public, mentions Nebius Token Factory + Nemotron 3.5 Super VL (`docs/demo-script.md`)
- [ ] Hosted URL (landing page on GitHub Pages) *or* repo URL with instructions (allowed for CLI/agents)
- [ ] Partner technologies selected on the form
- [ ] Feedback questions answered
- [ ] Submitted ≥ 3 days early
