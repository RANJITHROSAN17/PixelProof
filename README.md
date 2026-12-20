# PixelProof

> ### The PR reviewer that runs your code — and *sees* it. *(CLI: `proof`)*
> Open a pull request. Proof installs it, tests it, boots it, **measures** what changed pixel-by-pixel, and posts an evidence-grounded review — powered by **Nebius Token Factory** running **NVIDIA Nemotron 3.5 Super VL**.

[![Nebius AI Builder Hackathon](https://img.shields.io/badge/Nebius%20AI%20Builder%20Hackathon-2027-blue)](https://nebiusaibuilderhackathon.devpost.com/)
[![Model: Nemotron 3.5 Super VL](https://img.shields.io/badge/Model-nvidia%2FNemotron--3.5--Super--VL-green)](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b)
[![Tests](https://img.shields.io/badge/tests-44%20passed-brightgreen)](#testing)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Live product UI](https://img.shields.io/badge/live-product%20workspace-53dfa5)](https://ranjithrosan17.github.io/PixelProof/)

**[Open the live PixelProof review workspace →](https://ranjithrosan17.github.io/PixelProof/)**

---

## The 15-second story

| BASE (main) | HEAD (`fix/mobile-nav`) |
|---|---|
| ![clean mobile header](docs/images/demo-base-mobile.png) | ![broken mobile header](docs/images/demo-head-mobile.png) |
| ✅ structure tests **green** | ✅ structure tests **green** — but the nav now sits *on top of* the logo |

**Every existing AI reviewer misses the right image.** Proof measures an **18.25% pixel change** (bbox `0,8–390,844`), sends only that pair to Nemotron 3.5 Super VL, and posts a `request_changes` review with both screenshots as evidence — for **~$0.005**.

![BASE vs HEAD flicker](docs/images/demo.gif)

*Green tests both sides — only the measured pixels tell the truth.*

## How it works

```
PR opened ──▶ clone base + head ──▶ unified diff
          ──▶ sandbox: install + run the test suite          ← evidence #1
          ──▶ boot the app; Playwright shots of every route  ← evidence #2
              × viewport (desktop + mobile), dynamic
              regions masked out
          ──▶ pdiff: measure every BASE/HEAD pair            ← evidence #3
              · below noise floor → never sent to the model
              · above → sent WITH change % + bounding box
          ──▶ Nemotron 3.5 Super VL (Nebius Token Factory)
              returns strict JSON verdict
          ──▶ review posted: issues citing evidence,
              embedded screenshot pairs, exact $ cost
```

Every claim in a Proof review must cite a diff line, a test result, or a **measured** screenshot difference. No speculation — and the model is prompt-forbidden from contradicting the measurement.

## Why Proof (vs. the $24–72/seat incumbents)

| | CodeRabbit | Greptile | Qodo | **Proof** |
|---|---|---|---|---|
| Runs your code during review | paid add-on only | paid add-on only | ❌ | ✅ **always** (diff+tests+boot) |
| Visual BASE→HEAD evidence | Verify only | TREX video only | ❌ | ✅ every review, measured |
| False-positive control | ~15% FP | ~11 findings/run | ~25% FP | pixel pre-filter + evidence binding |
| Price | $24–72/dev/mo | $30/seat+credits | $30–38/user/mo | **~$0.005/review, no seats** |
| Open source | ❌ | ❌ | partial | ✅ **MIT** |
| Runs on your infra/CI | ❌ cloud | ❌ cloud | partial | ✅ laptop / CI / (Nebius VM) |

Full research + honest limitations: [`docs/competitive-analysis.md`](docs/competitive-analysis.md).

## Publish to GitHub

```bash
scripts/publish.sh                 # defaults: pixelproof + pixelproof-demo-app
scripts/publish.sh my-repo my-demo # custom names
```

Prints exact commands (or drives `gh` if installed) for both repos, the demo PR, Pages, and Actions secrets.

## Live Demo PR (Live on GitHub)

Inspect a real live run on GitHub right now:
👉 **[RANJITHROSAN17/pixelproof-demo-app#1](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/1)** — See the exact measured bounding box, tests breakdown, and Nemotron 3.5 Super VL review posted as an automatic PR comment.

## Quickstart

```bash
git clone <your-fork-url> proof && cd proof
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium            # screenshots (host-side)

cp .env.example .env
#   NEBIUS_API_KEY → https://tokenfactory.nebius.com → Profile → API Keys
#   GITHUB_TOKEN   → GitHub PAT (repo scope), needed for review-pr

proof smoke                            # proves Token Factory connectivity + cost
```

**No Docker? No problem.** Proof auto-selects a **local executor** for trusted repos (and falls back to it whenever Docker is unavailable). `PROOF_EXECUTOR=auto|local|docker` controls it; untrusted PRs should use `docker`.

### One-command working demo

```bash
proof doctor           # environment check + fix hints
proof demo             # doctor → full pipeline on proof-demo-app → dashboard
proof demo --mock      # same, but offline (no API key needed)
proof view             # serve the review dashboard at http://localhost:8787
```

`proof demo` runs the real pipeline: diff → tests → before/after screenshots →
pixel measurement → review → **self-contained dashboard** (`runs/<id>/index.html`)
showing verdict, issues, side-by-side BASE/HEAD pairs with measured %, diff,
test log, and exact model cost.

### Review a local pair of refs

```bash
proof review-local ../proof-demo-app --base main --head fix/mobile-nav
# → runs/<id>/{diff.patch, tests.log, shots/, review.md, review.json, meta.json, index.html}
```

### Review a real GitHub PR

```bash
proof review-pr your-org/your-repo --pr 42
# posts the review; screenshots land on the `proof-artifacts` branch
```

### Make any repo self-reviewing (GitHub Actions, zero servers)

Copy [`.github/workflows/proof.yml`](.github/workflows/proof.yml) + [`examples/proof.toml`](examples/proof.toml) into the target repo, add the `NEBIUS_API_KEY` secret — every PR gets reviewed.

### Webhook server (optional)

```bash
pip install -e ".[server]" && proof serve   # HMAC-verified, background reviews
```

## Evidence features (what makes reviews trustworthy)

- **Measured visual diffs** — `pdiff.py` thresholds every channel (tolerance 12), computes change ratio + bounding box *before* the model sees anything; sub-noise pairs are dropped (cost ↓, false positives ↓).
- **Dynamic-region masking** — timestamps/spinners/`[data-proof-mask]` elements are hidden in-browser so clock ticks never trigger regressions; per-repo selectors via `proof.toml`.
- **Cost transparency** — every review footer: model, calls, tokens in/out, **dollar cost**, elapsed seconds.
- **Failure-is-evidence** — red tests become `tests_interpretation`; a server that won't boot degrades to diff+tests review; GitHub post failures save locally. The stage log always reaches 5/5.
- **Three executors** — `local` (zero-dep quickstart), `docker` (untrusted code), `ssh` (Nebius AI Cloud VM, phase 2).
- **Tavily dependency advisories** — when a PR touches dependencies, changed packages are extracted from the diff and checked against Tavily Search for CVEs/advisories; findings become a fourth evidence type the model can cite (`src/proof/advisories.py`, skips gracefully without `TAVILY_API_KEY`).

## Target repo configuration (`proof.toml`)

```toml
[proof]
install = "npm ci || npm install"
test    = "npm test -- --runInBand || npm test"
dev     = "npm run dev"
port    = 5173
ready_path = "/"
routes = ["/", "/pricing", "/dashboard"]
mask_selectors = [".timestamp", "[data-live-count]"]
```

No file? Proof guesses from `package.json` / `pyproject.toml`. No `dev` command? Diff + tests only.

## Testing & benchmarks

```bash
pytest                       # 28 offline tests (pdiff, executors, prompt, e2e)
python eval/gen_fixtures.py  # build ProofBench synthetic cases
python eval/run.py --measure # offline pre-filter metrics
python eval/run.py --model   # live Nemotron metrics (uses your key)
```

**ProofBench — measure stage (offline, synthetic):**

```
precision 100%   recall 100%   accuracy 100%   (tp=3 fp=0 tn=2 fn=0)
```

Real-run integration (`scripts/e2e_mock.py`, model mocked): tests green on the broken branch → 1 pair above noise floor (mobile, 18.25%), 1 pair filtered (desktop) → `request_changes` posted with measured evidence.

## Repository layout

```
proof/
├── src/proof/
│   ├── nebius.py        # ⭐ the ONLY inference path — Nebius Token Factory
│   ├── advisories.py    # Tavily CVE/advisory evidence for changed deps
│   ├── pdiff.py         # measured pixel-diff pre-filter (false-positive killer)
│   ├── orchestrator.py  # diff → tests → shots → measure → review → post
│   ├── repo.py          # PR fetch, fork-safe refs, worktrees, diff
│   ├── sandbox.py       # executors: local / docker (+ ssh-ready), proof.toml
│   ├── capture.py       # masked Playwright pairs + noise-floor filtering
│   ├── review.py        # evidence packet, JSON schema, markdown render
│   ├── github.py        # artifacts branch + PR review posting
│   ├── viewer.py        # self-contained review dashboard (proof view)
│   ├── doctor.py        # environment checks (proof doctor)
│   ├── mock.py          # offline model stand-in (proof demo --mock)
│   ├── cli.py           # doctor | demo | view | smoke | review-pr | …
│   └── server.py        # FastAPI webhook (HMAC-verified)
├── .github/workflows/proof.yml   # self-reviewing CI for any repo
├── eval/                # ProofBench: fixtures + precision/recall harness
├── scripts/e2e_mock.py  # full offline pipeline validation
├── tests/               # 28 tests, zero network
├── landing/             # static landing page (GitHub Pages ready)
├── docs/                # competitive analysis, Nebius usage, demo script,
│                        #   architecture, submission draft, demo screenshots
├── PLAN.md              # milestones w/ kill criteria (Parth's rules applied)
└── CONTRIBUTING.md
```

Companion demo repo: **`proof-demo-app`** (clean `main` + deliberately broken `fix/mobile-nav`).

## How Nebius is used (the heart, not a bolt-on)

- **Nebius Token Factory** — *the only* inference path: `POST https://api.tokenfactory.nebius.com/v1/chat/completions`, model **`nvidia/Nemotron-3.5-Super-VL`** (120B/12B active, vision + reasoning). All calls in [`src/proof/nebius.py`](src/proof/nebius.py). No routers, no other providers.
- **NVIDIA track** — the model's *vision* is the differentiator: it classifies measured screenshot pairs no text-only reviewer can see. Submission details: [`docs/nebius-usage.md`](docs/nebius-usage.md).
- **Nebius AI Cloud (phase 2)** — `PROOF_SSH_*` remote sandbox executor on a preemptible VM: [`docs/architecture.md`](docs/architecture.md#phase-2-remote-executor-on-nebius-ai-cloud).

## Demo

🎬 **YouTube (≤3 min):** shot-by-shot storyboard in [`docs/demo-script.md`](docs/demo-script.md) — hook in 15s (green tests + broken UI), live pipeline, posted review with measured evidence, Nebius disclosure, architecture, close.

## Roadmap

- ✅ Core pipeline + measured visual evidence + 3 executors + ProofBench
- ✅ Tavily advisory evidence module (`advisories.py`, Search endpoint) — add `TAVILY_API_KEY` to activate
- 🔜 Composio GitHub toolkit as review-posting transport (Best Use of Composio)
- 🔜 Nebius AI Cloud SSH executor (both-products story)
- 🔜 3-second scroll capture + axe-core accessibility evidence

## License

[MIT](LICENSE) — see the LICENSE file at the repository root.
