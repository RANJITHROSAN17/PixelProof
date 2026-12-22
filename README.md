# PixelProof

> ### The PR reviewer that runs your code — and *sees* it.
> Open a pull request. PixelProof installs it, runs its tests, boots it, screenshots it, **measures** what changed pixel-by-pixel — then has **NVIDIA Nemotron 3.5 Super VL** on **Nebius Token Factory** post an evidence-grounded review. Every claim cites a diff line, a test result, or a measured screenshot difference. **≈$0.002 per review. No seats, no per-seat pricing.**

[![CI](https://github.com/RANJITHROSAN17/PixelProof/actions/workflows/ci.yml/badge.svg)](https://github.com/RANJITHROSAN17/PixelProof/actions/workflows/ci.yml)
[![Nebius AI Builder Hackathon](https://img.shields.io/badge/Nebius%20AI%20Builder%20Hackathon-2027-blue)](https://nebiusaibuilderhackathon.devpost.com/)
[![Live workspace](https://img.shields.io/badge/live-review%20workspace-53dfa5)](https://ranjithrosan17.github.io/PixelProof/)
[![Model: Nemotron 3.5 Super VL](https://img.shields.io/badge/Model-nvidia%2FNemotron--3.5--Super--VL-green)](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b)
[![Tests](https://img.shields.io/badge/tests-95%20passed-brightgreen)](#testing--results)
[![Showcase runs](https://img.shields.io/badge/showcase%20runs-22%2F22%20green-brightgreen)](https://github.com/RANJITHROSAN17/pixelproof-demo-app/actions)
[![License: MPL-2.0](https://img.shields.io/badge/License-MPL--2.0-blue.svg)](LICENSE)

**🌐 [Live review workspace](https://ranjithrosan17.github.io/PixelProof/)** · **🤖 [Auto-reviews on the showcase repo →](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3)** · **📦 [Source](https://github.com/RANJITHROSAN17/PixelProof)**

<sub>Contents: [15-second story](#the-15-second-story) · [Live surfaces](#live-surfaces-all-working-right-now) · [Live Mode](#live-mode--the-real-end-to-end-loop) · [How it works](#how-it-works) · [Comparison](#why-pixelproof-vs-the-2472seat-incumbents) · [Quickstart](#quickstart) · [Security](#security-model) · [Results](#testing--results) · [Roadmap](#roadmap)</sub>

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
| **[Review workspace](https://ranjithrosan17.github.io/PixelProof/)** | The product UI: overview, repositories, metrics, guardrails, integrations, and the review workspace with BASE/HEAD compare (split, overlay, heatmap), ⌘K command menu, exports, verdict history — plus **Live Mode** (below). Every panel renders live GitHub data; when the unauthenticated quota is exhausted it falls back to a committed snapshot and says so (`SNAPSHOT` chip) — never invented numbers. |
| **[Showcase repo](https://github.com/RANJITHROSAN17/pixelproof-demo-app)** | **22/22 pipeline runs green.** Five PRs, each reviewed automatically by `github-actions[bot]` — e.g. [PR #3](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3) carries all four evidence types: measured bbox, test breakdown, **Tavily CVE advisories**, and BASE/HEAD screenshots on `proof-artifacts`. Dependabot PRs get reviewed and approved too. |
| **CLI + dashboard** | `proof review-pr owner/repo --pr 42` → `proof view` → self-contained run dashboard with side-by-side evidence and exact $ cost. |

## Live Mode — the real end-to-end loop

The workspace is wired to GitHub for real. From the deployed UI:

1. **Connect** — paste a PAT (`repo` scope). The token lives in `localStorage` **only** and is sent exclusively to `api.github.com`; the UI shows you the token's actual scopes after connecting. The browser never sees the Nebius key — that lives in the target repo's Actions secrets.
2. **Pick a PR** — paste a URL (live-validated ✓/✗) or click an **open-PR chip** the picker fetches for that repo. The UI checks that `.github/workflows/proof.yml` is installed in the target repo.
3. **Dispatch** — `workflow_dispatch` queues a real GitHub Actions run; the UI polls it and renders the actual job steps live. **Close the modal and the run keeps going** — a topbar chip (`Reviewing … → Review ready`) and an action toast bring you back.
4. **Evidence in → review out** — the runner clones both refs, runs the test suite, captures BASE/HEAD screenshots, measures the pixel diff, calls Nebius, and posts the review as `github-actions[bot]` — plus the **`proof/visual-review` commit status** on the head SHA (add it to *required status checks* to gate merges on the verdict). The workspace shows the status as a chip next to Re-run.
5. **Read + decide** — the UI parses the posted review (verdict, issues with evidence, screenshot pairs, exact token/$ cost, session spend) and can post a human `APPROVE / REQUEST_CHANGES / COMMENT` back through the API. Your verdicts are remembered with deep links (**Evidence tab → Your verdicts**), and the whole review exports as **Markdown** or an **evidence JSON packet**.

**When something isn't set up or breaks, the product tells you exactly what to do:**

- **Repo without the workflow** → an in-app **setup wizard**: ① *Install workflow file* (written via the contents API with your token), ② live **secrets checklist** (NEBIUS required, TAVILY + COMPOSIO optional, one-click `gh secret set` commands), ③ *Re-check & start* — no dead ends.
- **Run fails** → a **fix card** names the failing step and the concrete fix (e.g. missing `NEBIUS_API_KEY` → the exact `gh secret set` command), with *Open Actions log* and *Re-run* buttons.
- **Secrets can't reach the event** (fork PRs, some bot events) → the run completes **green on purpose** and the step summary carries the three ways to fix it — a red X you can't act on is a bug, not a signal.
- **Flaky network mid-poll** → retries with visible progress instead of killing the run.

Try it: **Connect GitHub → New review →** `https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3`.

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
          ──▶ (optional) Composio: notify your team channel
              — honest sent / skipped / failed, never blocking
```

**The contract:** every claim in a review must cite a diff line, a test result, or a *measured* screenshot difference — and the model is prompt-forbidden from contradicting the measurement. That's how PixelProof keeps false positives down where LLM reviewers run wild. If screenshots can't be captured, the review says so explicitly instead of silently omitting them.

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

## Pricing — the business

**Free forever** for individuals and public open source. **Usage-based** for teams — cost-plus on real inference:

| Plan | Price | What you get |
|---|---|---|
| **OSS** | $0 | Unlimited reviews on public repos (you bring a Nebius key) |
| **Team** | **$0.005 / review** | Hosted pipeline, status-check gating, Slack/Composio notifications, no seat count, no per-seat tax |
| **Enterprise** | cost-plus + support | Self-hosted / Nebius AI Cloud VM executor, SSO, audit export |

The math that kills incumbents: **10,000 reviews/month = $50** versus CodeRabbit/Greptile/Qodo at **$24–72 × seats** — a5-person team pays **$1,440–4,320/year** there versus **~$600/year** here, *and* those tools don't run your code. Our cost basis is ≈$0.002/review on Nebius Token Factory, so the margin is honest and auditable per run (every review footer prints the exact spend).

## Quickstart

```bash
git clone https://github.com/RANJITHROSAN17/PixelProof.git proof && cd proof
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium            # screenshots (host-side)

# zero-key offline run (works immediately):
proof review-local ./your-repo --base main --head my-branch
proof view                             # dashboard at http://localhost:8787

# live model (Nebius Token Factory):
cp .env.example .env                   # NEBIUS_API_KEY ← tokenfactory.nebius.com
proof smoke                            # connectivity + model list + cost
proof review-pr owner/repo --pr 123     # full pipeline on any GitHub PR
```

**No Docker? No problem.** `PROOF_EXECUTOR=auto|local|docker` — `auto` (default) uses Docker when available and falls back to local; pin `local` for trusted repos and `docker` for untrusted PR code.

**No API key yet?** `proof review-local` auto-runs the full pipeline with a **clearly-labeled offline mock** (the review says `MOCK` in its footer; `--mock` forces it) — the demo never dead-ends.

## CLI reference

| Command | What it does |
|---|---|
| `proof doctor` | Environment checklist + fix hints + readiness report |
| `proof view [run]` | Serve a run's dashboard (verdict, measured pairs, diff, cost) |
| `proof smoke` | Prove Token Factory connectivity + list Nemotron models |
| `proof review-local PATH --base main [--head …]` | Review two refs of any local repo |
| `proof review-pr owner/repo --pr 42` | Full pipeline on a GitHub PR → posts the review |
| `proof serve` | HMAC-verified webhook server (background reviews) |

**Make any repo self-reviewing (zero servers):** either use the **setup wizard in the workspace** (installs the workflow file and walks you through the secrets), or copy [`.github/workflows/proof.yml`](.github/workflows/proof.yml) + [`examples/proof.toml`](examples/proof.toml) into the target repo and add the `NEBIUS_API_KEY` secret — every PR gets reviewed. Add the same secrets under **Settings → Secrets → Dependabot** and even Dependabot PRs come back reviewed. *(This is exactly how the [showcase PR #3](https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/3) gets its reviews — from `github-actions[bot]`.)*

## Evidence features (what makes reviews trustworthy)

- **Measured visual diffs** — `pdiff.py` thresholds every channel (tolerance 12) and computes change ratio + bounding box *before* any model call; sub-noise pairs are dropped → cost down, false positives down.
- **Dynamic-region masking** — timestamps, spinners and `[data-proof-mask]` elements are hidden in-browser so clock ticks never trigger regressions; per-repo selectors via `proof.toml`.
- **Cost transparency** — every review footer prints model, calls, tokens in/out, **dollar cost**, elapsed seconds; the UI adds a session spend total across runs.
- **Failure-is-evidence** — red tests become `tests_interpretation`; a server that won't boot degrades to a diff+tests review; a run that can't capture screenshots says so in the posted review; GitHub post failures save locally. The stage log always reaches its final step, and cleanup hiccups can never turn a posted review into a failed run.
- **Three executors** — `local` (zero-dependency quickstart), `docker` (untrusted code), `ssh` (Nebius AI Cloud VM, phase 2).
- **Tavily dependency advisories** — dependency changes are extracted from the diff and checked via Tavily Search for CVEs/advisories; findings become a fourth evidence type the model can cite (`src/proof/advisories.py`, skips gracefully without `TAVILY_API_KEY`).
- **Composio notifications** — after a review posts, `src/proof/notify.py` can notify your team channel through Composio (default `SLACK_SEND_MESSAGE`, env-overridable). No connected account → honest `skipped`, never a failed run.

## Security model

| Surface | Where it lives | Rule |
|---|---|---|
| Your GitHub PAT | Browser `localStorage` | Sent **only** to `api.github.com`; shown scopes after connect; disconnect clears it |
| `NEBIUS_API_KEY` · `TAVILY_API_KEY` · `COMPOSIO_API_KEY` | Repo **Actions secrets** (+ **Dependabot secrets** for bot PRs) | Server-side only — never in the browser, never in commits |
| Fork / secret-less events | Workflow guard | Run completes **green** with fix instructions in the step summary instead of a crashing red X |
| Webhook server (`proof serve`) | Your machine | HMAC-verified requests |
| Source | MPL-2.0 | File-level copyleft — see [License](#license--mpl-20) |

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

```bash
pytest                                # 95 offline tests (pdiff, executors, prompt, viewer, notify, status, advisories, capture+a11y, ssh executor, proofbench, e2e)
python scripts/check_views.py         # landing views       53 checks
python scripts/check_ui.py            # landing UI flows    80 checks
python scripts/check_audit.py         # full option audit   48 checks
ruff check --select E9,F63,F7,F82 src tests scripts   # real errors only
python eval/gen_fixtures.py           # build ProofBench synthetic cases
python eval/run.py --measure          # offline pre-filter metrics (no key needed)
python eval/run.py --model            # live Nemotron metrics (uses your key)
python eval/export_sft.py --out data/proofbench_sft.jsonl   # SFT JSONL for fine-tuning
```

CI (`.github/workflows/ci.yml`) runs every one of those gates on each push and PR — the badge above is the same suite you run locally.

### Live Mode: one-click connect (OAuth device flow)

The connect modal offers **Authorize with GitHub** (device flow) alongside the
token paste. It needs a public OAuth client id — the client id is not a secret:

1. Create an OAuth app (Settings → Developer settings → New OAuth App),
   callback URL = your deployed Pages URL, and enable **Device flow**.
2. Open the site as `https://…/PixelProof/?client_id=YOUR_ID` once — the id is
   remembered in this browser (or set it in the `<meta name="proof-client-id">`
   tag at build time).
3. Click **Authorize with GitHub** → enter the shown code at
   `github.com/login/device` → the app stores the token and connects.

Without a client id (or if the browser blocks the request) the modal says so
honestly and the token path keeps working — no dead ends.

| Check | Result |
|---|---|
| Unit + integration suite (`pytest`) | **95/95 passed** (zero network) |
| Product UI, mocked GitHub (Playwright) | **80/80** — connect (PAT + OAuth device flow), notifications bell, dispatch, parse, post, wizard, fix cards, background runs, exports, picker, laptop-width layout |
| Workspace views | **53/53** |
| Deployed Pages audit (live site) | **48/48** — nav, repos, metrics, evidence viewer, integrations, notification bell, zero console errors |
| ProofBench measure stage (offline) | **precision 100% · recall 100%** (tp=3 fp=0 tn=2 fn=0) |
| Full pipeline e2e (mocked model) | tests green on broken branch → 1 pair above floor (18.25%), 1 filtered → `request_changes` |
| **Live showcase** (real GitHub Actions) | **22/22 runs green**, reviews auto-posted on 5 PRs, ≈$0.001–0.009 per run |
| **Live review** (real Nemotron 3.5 Super VL) | correct root cause + grounded in our measurement → **$0.0020 · 8.0s** |

## Integrations

- **GitHub** — Actions as the compute plane (`workflow_dispatch` / `repository_dispatch` / `pull_request`), REST API from the UI for dispatch, polling, reading and posting reviews. Artifacts pushed to a `proof-artifacts` branch.
- **Nebius Token Factory** — the *only* inference path (see below).
- **Tavily** — **Search + Extract** endpoints: Search finds dependency CVE/advisory hits, Extract pulls the advisory page text so the model cites real content, not snippets (`src/proof/advisories.py`).
- **Composio** — post-review team notifications (Slack default) **and opt-in follow-up issues**: `PROOF_FOLLOWUP_ISSUE=1` turns a `request_changes` verdict's findings into a tracked GitHub issue via the GitHub toolkit (`src/proof/notify.py`). See [`docs/nebius-usage.md`](docs/nebius-usage.md).

## How Nebius is used (the heart, not a bolt-on)

- **Nebius Token Factory** — *the only* inference path: `POST https://api.tokenfactory.nebius.com/v1/chat/completions`, model **`nvidia/Nemotron-3.5-Super-VL`** (120B total / 12B active, vision + reasoning + tool use). All calls live in [`src/proof/nebius.py`](src/proof/nebius.py) — no routers, no other providers.
- **NVIDIA track** — the model's *vision* is the differentiator: it classifies **measured** screenshot pairs no text-only reviewer can see. It catches a mobile-only overlap that the project's own tests pass. Submission details: [`docs/nebius-usage.md`](docs/nebius-usage.md).
- **Nebius AI Cloud (phase 2)** — `PROOF_SSH_*` remote sandbox executor on a preemptible VM: [`docs/architecture.md`](docs/architecture.md#phase-2-remote-executor-on-nebius-ai-cloud).

## Repository layout

```
PixelProof/
├── src/proof/
│   ├── nebius.py        # ⭐ the ONLY inference path — Nebius Token Factory
│   ├── advisories.py    # Tavily CVE/advisory evidence for changed deps
│   ├── notify.py        # Composio post-review notifications (honest skip/fail)
│   ├── pdiff.py         # measured pixel-diff pre-filter (false-positive killer)
│   ├── orchestrator.py  # diff → tests → shots → measure → review → post → notify
│   ├── repo.py          # PR fetch, fork-safe refs, worktrees, diff
│   ├── sandbox.py       # executors: local / docker (+ ssh-ready), proof.toml
│   ├── capture.py       # masked Playwright pairs + noise-floor filtering
│   ├── review.py        # evidence packet, JSON schema, markdown render
│   ├── github.py        # artifacts branch + PR review posting
│   ├── viewer.py        # self-contained review dashboard (proof view)
│   ├── doctor.py        # environment checks (proof doctor)
│   ├── mock.py          # offline model stand-in (tests / offline CI)
│   ├── cli.py           # doctor | view | smoke | review-pr | …
│   └── server.py        # FastAPI webhook (HMAC-verified)
├── .github/workflows/proof.yml   # self-reviewing CI for any repo (fork-safe guard)
├── .github/workflows/pages.yml   # deploys the product UI to GitHub Pages
├── landing/             # interactive product workspace (Pages) + OG card + favicon
├── eval/                # ProofBench: fixtures + precision/recall harness
├── scripts/             # e2e_mock.py, publish.sh
├── tests/               # 54 tests, zero network
├── docs/                # competitive analysis, Nebius usage, submission docs,
│                        #   architecture, icon map, evidence screenshots
├── PLAN.md              # milestones w/ kill criteria (Parth's rules applied)
└── CONTRIBUTING.md
```

Companion showcase repo: **[pixelproof-demo-app](https://github.com/RANJITHROSAN17/pixelproof-demo-app)** — clean `main` + deliberately broken `fix/mobile-nav`, bot-reviewed end-to-end (22/22 green runs).

## Demo video

🎬 **YouTube (≤3 min):** shot-by-shot storyboard in [`docs/demo-script.md`](docs/demo-script.md) — hook in 15s (green tests + broken UI), live pipeline, posted review with measured evidence, Nebius disclosure, architecture, close.

## Roadmap

- ✅ Core pipeline + measured visual evidence + 3 executors + ProofBench (100% precision/recall)
- ✅ Tavily advisory evidence module — live against real CVE findings
- ✅ Interactive product workspace on GitHub Pages + social cards
- ✅ GitHub Actions self-review — workflow + live reviews across the showcase repo (22/22 green)
- ✅ Live Mode — connect → open-PR picker → dispatch → live steps → parsed review → real decision posting
- ✅ **Composio notifications** after review post (`notify.py`, Slack default, honest skip/fail)
- ✅ **Run resilience + real-user UX** — Dependabot secrets, fork guard (green skip + fix instructions), failure→fix cards, in-app setup wizard, background runs with topbar chip, exports (Markdown/JSON), verdict history, session spend
- ✅ **Leader pack** — merge-gating `proof/visual-review` status, four-suite CI on every push, Tavily **Search + Extract**, Composio **findings → GitHub issue**, live Actions metrics, accessibility pass, tagged `v0.1.0`
- ✅ **OAuth one-click connect** — GitHub device flow in the connect modal (`?client_id=` or meta tag; PAT fallback stays; honest blocked/not-configured states) ([`docs/proofbench.md`](docs/proofbench.md) → Live Mode note in README)
- ✅ **Nebius AI Cloud SSH executor** — `PROOF_SSH_*` runs the same Docker sandbox on a preemptible VM: rsync, remote containers, local port-forward ([`docs/architecture.md`](docs/architecture.md#phase-2-remote-executor-on-nebius-ai-cloud))
- ✅ **3-second scroll capture + axe-core accessibility evidence** — 4 scroll segments per route×viewport, vendored axe-core, honest skipped/ran reporting ([`docs/proofbench.md`](docs/proofbench.md))
- ✅ **ProofBench published** — protocol + dataset documented ([`docs/proofbench.md`](docs/proofbench.md)), SFT exporter ([`eval/export_sft.py`](eval/export_sft.py)), fine-tuning on **Nebius preemptible GPU VMs** step-by-step ([`docs/fine-tune-runbook.md`](docs/fine-tune-runbook.md))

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

*Built for the [Nebius AI Builder Hackathon](https://nebiusaibuilderhackathon.devpost.com/) · inference: **Nebius Token Factory** · model: **nvidia/Nemotron-3.5-Super-VL** · web data: **Tavily** · notifications: **Composio***
