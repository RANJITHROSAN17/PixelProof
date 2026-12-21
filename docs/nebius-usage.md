# How Proof uses Nebius (submission notes)

*For the "project description" field and the NVIDIA track's "include in your entry" requirements.*

## Nebius products used

### 1. Nebius Token Factory — REQUIRED, core AI workload

| | |
|---|---|
| **What** | All model inference for the review engine |
| **Endpoint** | `POST https://api.tokenfactory.nebius.com/v1/chat/completions` (OpenAI-compatible) |
| **Auth** | `NEBIUS_API_KEY` bearer token, read from environment only |
| **Model version** | **`nvidia/Nemotron-3.5-Super-VL`** — NVIDIA Nemotron 3.5 Super VL, 120B total / 12B active parameters (vision-language reasoning + tool use), OpenMDW 1.1 license |
| **Hosting provider** | **Nebius Token Factory** public endpoint (verified live: model available in catalog, $0.30 / $0.90 per 1M input/output tokens) |
| **Code** | [`src/proof/nebius.py`](../src/proof/nebius.py) — `NebiusClient.review()` builds a multimodal message (prompt + base64 screenshot images) and calls the Token Factory chat-completions API **directly**. No routers, no third-party providers, no local inference. |
| **Where it runs in the product** | Every single review: the model receives (a) unified diff, (b) test-suite output, (c) ordered BASE→HEAD screenshot pairs, and returns a strict JSON verdict (`verdict`, `issues[]`, `visual_regressions[]`, `tests_interpretation`). |

**Why this model:** visual regressions require *seeing* the rendered UI. Nemotron 3.5 Super VL is the vision-reasoning model Nebius positions for "agents that combine visual understanding with reasoning and tool use" — exactly Proof's job. Text-only models cannot catch "the nav now overlaps the logo on mobile."

**Transparency:** every review prints a usage line — model, call count, tokens in/out, estimated cost (typically **<$0.01 per review**), and elapsed time. The same line appears in the PR comment footer.

### 2. Nebius AI Cloud — phase 2 (stretch)

The Docker sandbox (install/test/server/screenshots) currently runs on the reviewer's machine or GitHub Actions runners. Phase 2 adds `PROOF_SSH_*` config to execute sandboxes on a **Nebius AI Cloud preemptible VM** (low-cost GPU/CPU compute), making Proof fully hosted and using both Nebius products. Design notes: [`architecture.md`](architecture.md#phase-2-remote-executor-on-nebius-ai-cloud).

## NVIDIA track requirements checklist

- ✅ **Where/how used:** screenshot-pair visual regression analysis + evidence-grounded review generation (see `nebius.py`, `review.py`)
- ✅ **Model version:** `nvidia/Nemotron-3.5-Super-VL`
- ✅ **Hosting provider:** Nebius Token Factory
- ✅ **Demonstrated in code:** multimodal `chat.completions` call with image inputs
- ✅ **Demonstrated in demo:** before/after screenshots → model flags a real visual regression (storyboard: `docs/demo-script.md`)

## Partner tools status

- **Tavily** — planned: fetch CVE/advisory data for changed dependencies as additional review evidence (Search + Extract endpoints).
- **Composio** — shipped: `src/proof/notify.py` sends review notifications through the Composio toolkit (default `SLACK_SEND_MESSAGE`, env-overridable) after the review posts; missing connected accounts are reported honestly as skipped.
