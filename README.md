# PixelProof

> ### The PR reviewer that runs your code — and *sees* it.
> Open a pull request. PixelProof installs it, runs its tests, boots it, screenshots it, **measures** what changed pixel-by-pixel — then has **NVIDIA Nemotron 3.5 Super VL** on **Nebius Token Factory** post an evidence-grounded review. Every claim cites a diff line, a test result, or a measured screenshot difference. **≈$0.002 per review.**

[![Nebius AI Builder Hackathon](https://img.shields.io/badge/Nebius%20AI%20Builder%20Hackathon-2027-blue)](https://nebiusaibuilderhackathon.devpost.com/)
[![Live workspace](https://img.shields.io/badge/live-review%20workspace-53dfa5)](https://ranjithrosan17.github.io/PixelProof/)
[![Model: Nemotron 3.5 Super VL](https://img.shields.io/badge/Model-nvidia%2FNemotron--3.5--Super--VL-green)](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b)
[![Tests](https://img.shields.io/badge/tests-44%20passed-brightgreen)](#testing--results)
[![License: MPL-2.0](https://img.shields.io/badge/License-MPL--2.0-blue.svg)](LICENSE)

**🌐 [Live review workspace](https://ranjithrosan17.github.io/PixelProof/)** · **🔍 [Real auto-posted reviews → PR #3](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3)** · **📦 [Source](https://github.com/RANJITHROSAN17/PixelProof)**

---

## The 15-second story

| BASE (main) | HEAD (`fix/mobile-nav`) |
|---|---|
| ![clean mobile header](docs/images/demo-base-mobile.png) | ![broken mobile header](docs/images/demo-head-mobile.png) |
| ✅ tests **green** | ✅ tests **green** — the nav now sits *on top of* the logo |

**Every text-only reviewer misses the right image.** PixelProof measures an **18.25% pixel change** (bbox `0,8–390,844`), filters out the pixel-identical desktop pair *before spending a token*, and posts `request_changes` with both screenshots as evidence — **1,436 in / 1,794 out tokens = $0.0020, 8.0 seconds.**

![BASE vs HEAD flicker](docs/images/demo.gif)

*Green tests on both sides — only the measured pixels tell the truth.*

## Live surfaces (all working right now)

| Surface | What to look at |
|---|---|
| **[Review workspace](https://ranjithrosan17.github.io/PixelProof/)** | Interactive product UI: tabs, BASE/HEAD evidence compare with split + overlay, measured badges, ⌘K command menu — plus **Live Mode** (see below) |
| **[Demo PR #3](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3)** | Reviews **posted automatically by `github-actions[bot]`** with **all four evidence types**: measured bbox (1.17% hero change), test breakdown, **Tavily CVE advisories** (CVE-2024-35195 + Flask 3.0.3), BASE/HEAD screenshots on `proof-artifacts` |
| **CLI + dashboard** | `proof demo` → `proof view` → self-contained run dashboard with side-by-side evidence and exact $ cost |

## Live Mode — the real end-to-end loop

The workspace is wired to GitHub for real. From the deployed UI:

1. **Connect** — paste a PAT (`repo` scope). It is stored in `localStorage` **only** and sent exclusively to `api.github.com`. The browser never sees the Nebius key — that lives in the target repo's Actions secrets.
2. **Pick a PR** — *New review* validates that `.github/workflows/proof.yml` is installed in the target repo.
3. **Dispatch** — `workflow_dispatch` queues a real GitHub Actions run; the UI polls it and renders the actual job steps live.
4. **Evidence in → review out** — the runner clones both refs, runs the test suite, captures BASE/HEAD screenshots, measures the pixel diff, calls Nebius, and posts the review as `github-actions[bot]`.
5. **Read + decide** — the UI parses the posted review (verdict, issues with evidence, screenshot pairs, exact token/$ cost) and can post a human `APPROVE / REQUEST_CHANGES / COMMENT` back through the API.

Panels outside that loop (history, metrics, guardrails) are labeled **DEMO DATA** in the topbar; after a successful live run the chip flips to **LIVE**. Try it: **Connect GitHub → New review →** `https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3`.

## How it works

```
PR opened ──▶ clone base + head ──▶ unified diff
          ──▶ sandbox: install + run the test suite           ← evidence #1
          ──▶ boot the app; Playwright shots of every route   ← evidence #2
              × viewport (desktop + mobile), dynamic
              regions masked out (timestamps, spinners)
          ──▶ pdiff: measure every BASE/HEAD pair             ← evidence #3
              · below noise floor → never sent to the model
              · above → sent WITH change % + bounding box
          ──▶ (optional) Tavily: changed deps → CVE check     ← evidence #4
          ──▶ Nemotron 3.5 Super VL (Nebius Token Factory)
              returns a strict JSON verdict
          ──▶ review posted: issues citing evidence, embedded
              screenshot pairs, exact token + dollar cost
```

**The contract:** every claim in a review must cite a diff line, a test result, or a *measured* screenshot difference — and the model is prompt-forbidden from contradicting the measurement. That's how PixelProof keeps false positives down where LLM reviewers run wild.

## Why PixelProof (vs. the $24–72/seat incumbents)

| | CodeRabbit | Greptile | Qodo | **PixelProof** |
|---|---|---|---|---|
| Runs your code during review | paid add-on only | paid add-on only | ❌ | ✅ **always** (diff + tests + boot) |
| Visual BASE→HEAD evidence | *Verify* only | *TREX* only | ❌ | ✅ every review, **measured** |
| False-positive control | ~15% FP | ~11 findings/run | ~25% FP | pixel pre-filter + evidence binding |
| Price | $24–72/dev/mo | $30/seat + credits | $30–38/user/mo | **≈$0.002/review, no seats** |
| Open source | ❌ | ❌ | partial | ✅ **MPL-2.0** (no closed clones) |
| Runs on your infra / CI | ❌ cloud | ❌ cloud | partial | ✅ laptop / CI / (Nebius VM) |

Market research + honest limitations: [`docs/competitive-analysis.md`](docs/competitive-analysis.md).

## Quickstart

```bash
git clone https://github.com/RANJITHROSAN17/PixelProof.git proof && cd proof
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium            # screenshots (host-side)

# zero-key offline demo (works immediately):
proof demo --mock && proof view        # dashboard at http://localhost:8787

# live model (Nebius Token Factory):
cp .env.example .env                   # NEBIUS_API_KEY ← tokenfactory.nebius.com
proof smoke                            # connectivity + model list + cost
proof demo                             # full pipeline with the real model
```

**No Docker? No problem.** PixelProof auto-selects a **local executor** for trusted repos (and whenever Docker is unavailable). `PROOF_EXECUTOR=auto|local|docker`; untrusted PRs should use `docker`.

## CLI reference

| Command | What it does |
|---|---|
| `proof doctor` | Environment checklist + fix hints + readiness report |
| `proof demo [--mock]` | One-command pipeline on the demo repo → dashboard |
| `proof view [run]` | Serve a run's dashboard (verdict, measured pairs, diff, cost) |
| `proof smoke` | Prove Token Factory connectivity + list Nemotron models |
| `proof review-local PATH --base main [--head …]` | Review two refs of any local repo |
| `proof review-pr owner/repo --pr 42` | Full pipeline on a GitHub PR → posts the review |
| `proof serve` | HMAC-verified webhook server (background reviews) |

**Make any repo self-reviewing (zero servers):** copy [`.github/workflows/proof.yml`](.github/workflows/proof.yml) + [`examples/proof.toml`](examples/proof.toml) into the target repo, add the `NEBIUS_API_KEY` secret — every PR gets reviewed. *(This is exactly how [demo PR #3](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3) gets its reviews — from `github-actions[bot]`.)*

## Evidence features (what makes reviews trustworthy)

- **Measured visual diffs** — `pdiff.py` thresholds every channel (tolerance 12) and computes change ratio + bounding box *before* any model call; sub-noise pairs are dropped → cost down, false positives down.
- **Dynamic-region masking** — timestamps, spinners and `[data-proof-mask]` elements are hidden in-browser so clock ticks never trigger regressions; per-repo selectors via `proof.toml`.
- **Cost transparency** — every review footer prints model, calls, tokens in/out, **dollar cost**, elapsed seconds.
- **Failure-is-evidence** — red tests become `tests_interpretation`; a server that won't boot degrades to a diff+tests review; GitHub post failures save locally. The stage log always reaches its final step.
- **Three executors** — `local` (zero-dependency quickstart), `docker` (untrusted code), `ssh` (Nebius AI Cloud VM, phase 2).
- **Tavily dependency advisories** — dependency changes are extracted from the diff and checked via Tavily Search for CVEs/advisories; findings become a fourth evidence type the model can cite (`src/proof/advisories.py`, skips gracefully without `TAVILY_API_KEY`).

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

No file? PixelProof guesses from `package.json` / `pyproject.toml`. No `dev` command? Diff + tests only.

## Testing & results

```bash pytest                       # 44 offline tests (pdiff, executors, prompt, viewer, e2e)
python eval/gen_fixtures.py  # build ProofBench synthetic cases
python eval/run.py --measure # offline pre-filter metrics (no key needed)
python eval/run.py --model   # live Nemotron metrics (uses your key)
```

| Benchmark | Result |
|---|---|
| Unit + integration suite | **44/44 passed** (zero network) |
| ProofBench measure stage (offline) | **precision 100% · recall 100%** (tp=3 fp=0 tn=2 fn=0) |
| Full pipeline e2e (mocked model) | tests green on broken branch → 1 pair above floor (18.25%), 1 filtered → `request_changes` |
| **Live review** (real Nemotron 3.5 Super VL) | correct root cause + grounded in our measurement → **$0.0020 · 8.0s** |
| Product UI audit (live Pages) | **16/16** — interactions, linkage, zero console errors, no overflow desktop + mobile |

## How Nebius is used (the heart, not a bolt-on)

- **Nebius Token Factory** — *the only* inference path: `POST https://api.tokenfactory.nebius.com/v1/chat/completions`, model **`nvidia/Nemotron-3.5-Super-VL`** (120B total / 12B active, vision + reasoning + tool use). All calls live in [`src/proof/nebius.py`](src/proof/nebius.py) — no routers, no other providers.
- **NVIDIA track** — the model's *vision* is the differentiator: it classifies **measured** screenshot pairs no text-only reviewer can see. The demo shows it catching a mobile-only overlap that the project's own tests pass. Submission details: [`docs/nebius-usage.md`](docs/nebius-usage.md).
- **Nebius AI Cloud (phase 2)** — `PROOF_SSH_*` remote sandbox executor on a preemptible VM: [`docs/architecture.md`](docs/architecture.md#phase-2-remote-executor-on-nebius-ai-cloud).

## Repository layout

```
PixelProof/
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
├── .github/workflows/pages.yml   # deploys the product UI to GitHub Pages
├── landing/             # interactive product workspace (Pages) + OG card + favicon
├── eval/                # ProofBench: fixtures + precision/recall harness
├── scripts/             # e2e_mock.py, publish.sh
├── tests/               # 44 tests, zero network
├── docs/                # competitive analysis, Nebius usage, demo storyboard,
│                        #   architecture, submission draft, evidence screenshots
├── PLAN.md              # milestones w/ kill criteria (Parth's rules applied)
└── CONTRIBUTING.md
```

Companion demo repo: **[pixelproof-demo-app](https://github.com/RANJITHROSAN17/pixelproof-demo-app)** (clean `main` + deliberately broken `fix/mobile-nav` → bot-reviewed on [PR #2](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/2); [PR #3](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3) adds dependency + visual evidence with live Tavily advisories).

## Demo video

🎬 **YouTube (≤3 min):** shot-by-shot storyboard in [`docs/demo-script.md`](docs/demo-script.md) — hook in 15s (green tests + broken UI), live pipeline, posted review with measured evidence, Nebius disclosure, architecture, close.

## Roadmap

- ✅ Core pipeline + measured visual evidence + 3 executors + ProofBench
- ✅ Tavily advisory evidence module (`advisories.py`, Search endpoint) — **live**: key wired into local `.env` + the demo repo's Actions secrets, verified against real CVE findings
- ✅ Interactive product workspace on GitHub Pages + social cards
- ✅ GitHub Actions self-review — dispatchable workflow, live reviews on [demo PR #2](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/2)
- ✅ Live Mode in the workspace: connect → dispatch → live run steps → parsed review → real decision posting
- 🔜 Composio GitHub toolkit as review-posting transport (Best Use of Composio)
- 🔜 Nebius AI Cloud SSH executor (both-products story)
- 🔜 3-second scroll capture + axe-core accessibility evidence

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Ground rules: one inference path (`nebius.py`), evidence over opinion, failures are evidence, tests for anything measurable.

## License — [MPL-2.0](LICENSE)

**Mozilla Public License 2.0** — file-level copyleft, and the strongest anti-clone license the hackathon rules allow (OSI-approved, explicitly listed):

- 🚫 **No closed duplicates.** Anyone who redistributes this code — fork, rebrand, or product — must keep these files open under MPL **and publish their modifications**. Shipping an exact *closed* copy is legally impossible.
- 🏷️ **Your brand stays yours.** MPL grants **no trademark rights**: the PixelProof name and logo remain exclusively yours, enforceable even though the code is open.
- 💰 **Open-core money path.** You retain full rights to sell a hosted **PixelProof Cloud**, support, and premium features as proprietary products — the repo earns trust, the service earns revenue.
- ✅ **Hackathon-compliant.** OSI-approved and named in the official rules.

Stripping the LICENSE and shipping anyway is copyright infringement under any license — DMCA takedown applies. Real defensibility still comes from execution, brand, and speed: see [`docs/competitive-analysis.md`](docs/competitive-analysis.md).

---

*Built for the [Nebius AI Builder Hackathon](https://nebiusaibuilderhackathon.devpost.com/) · inference: **Nebius Token Factory** · model: **nvidia/Nemotron-3.5-Super-VL** · web data: **Tavily** (optional)*
