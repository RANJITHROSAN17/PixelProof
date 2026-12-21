# Proof — architecture

## System overview

```mermaid
flowchart TD
    subgraph Trigger
        A[GitHub PR opened] --> W[proof.yml / webhook / CLI]
        L[Local: proof review-local] --> W
    end

    W --> C[repo.py: clone + worktrees<br/>base_sha / head_sha]
    C --> D[repo.py: unified diff<br/>+ numstat]

    D --> S[sandbox.py: Docker<br/>install + test suite]
    S --> T[(tests.log<br/>exit code)]

    D --> CAP[capture.py]
    S --> CAP
    CAP --> SH[Playwright before/after<br/>route × viewport PNGs]

    D --> R[review.py: packet builder]
    T --> R
    SH --> R

    R -->|prompt + images| N[Nebius Token Factory<br/>api.tokenfactory.nebius.com/v1<br/>nvidia/Nemotron-3.5-Super-VL]
    N -->|JSON verdict| M[render_markdown<br/>+ cost report]

    M --> GH[github.py: post PR review<br/>+ proof-artifacts branch]
    M --> F[(runs/id/<br/>review.md review.json<br/>diff tests shots)]
```

## Design decisions

### 1. Evidence before opinion (the "sees it" contract)
`review.py` forces every issue to carry `evidence` (diff line, test output, or
screenshot observation). The system prompt forbids speculation. This is what
separates Proof from diff-reading LLM reviewers, and it's what makes runs
believable: judges see claims *and* the screenshots that back them.

### 2. BASE/HEAD image ordering is a contract, not a convention
`capture.py` returns pairs; `review.flatten_images()` interleaves them
`[base, head]` and the prompt states the order explicitly. Nemotron's job is
comparison, so mislabeled order would silently invert every conclusion — the
unit tests pin this behavior.

### 3. Failures are evidence, not exceptions
- Test suite red → `tests_interpretation` explains whether the diff caused it.
- Dev server won't boot → capture degrades to `skipped_reason`, review continues diff+tests.
- GitHub post fails → review still saved under `runs/`, warning logged.
Demo-day rule: the stage log should always reach step 5/5.

### 4. One inference path (rule #3: organiser tech is the hero)
`nebius.py` is the *only* module allowed to talk to a model. No fallback
providers. Model + base URL + key come from `Settings`. Adding a second model
later = one new entry in `MODEL_PRICING` and a config flag.

### 5. Target repos describe themselves (`proof.toml`)
Keeps Proof generic (any stack) while letting each repo declare install/test/dev/routes.
Absent config → ecosystem guessing (`package.json` ⇒ npm, `pyproject.toml` ⇒ pytest).

### 6. Screenshots travel in-repo (`proof-artifacts` branch)
GitHub comments can't host uploads; raw.githubusercontent URLs are stable and
work in the PR UI without third-party image hosts (also keeps runs offline-safe).

## Phase 2: remote executor on Nebius AI Cloud — **shipped** (`PROOF_EXECUTOR=ssh`)

```
orchestrator ──ssh──▶ preemptible VM (docker + playwright preinstalled)
                      └── same DockerSandbox API, just executed remotely
```

- Config: `PROOF_SSH_HOST/USER/KEY_PATH/PORT` (`.env.example`).
- Implementation (shipped): `DockerExecutor(ssh=SshTarget)` — worktree rsynced
  once, `run_script`/`start_server` run the same docker commands through
  `ssh -i key user@host`, and `start_server` opens a local port-forward so
  capture/`_wait_ready` keep targeting `127.0.0.1`. `PROOF_EXECUTOR=ssh`
  without `PROOF_SSH_HOST` fails loudly; unset → local behavior unchanged.
- Why preemptible: reviews are short-lived and fault-tolerant (rerun on
  preemption) — cheapest way to stretch the $25 AI Cloud credits.
- Submission story: "core AI inference on Token Factory; heavy sandbox
  execution on AI Cloud" → both products, honestly used.

## Security posture

- Secrets only via environment (`.env` is git-ignored; never logged).
- Webhook verifies `X-Hub-Signature-256` with constant-time compare.
- Target code runs **only** inside Docker with no repo credentials mounted;
  artifacts push uses the Proof bot's own token, scoped to one branch.
- Review comments never include raw env values — only diff/test/screenshot
  evidence the repo already exposes.

## Cost & latency budget (per review)

| Stage | Typical | Notes |
|---|---|---|
| clone + worktrees | 2–10 s | small repos, partial clone later |
| install + tests (Docker) | 30–180 s | cached layers dominate |
| screenshots (2 refs × routes × 2 viewports) | 10–30 s | server boot included |
| **Nemotron VL call (Token Factory)** | **8–25 s** | 4–8 images, ~$0.003–0.01 |
| artifacts + post | 3–8 s | |
| **Total** | **~1–4 min** | within a 3-min run if pre-warmed |

## Failure modes

| Failure | Handling |
|---|---|
| No `NEBIUS_API_KEY` | exit with exact setup URL (config.require_nebius) |
| Model returns reasoning-only | raise with "increase max_tokens" hint |
| JSON malformed | `parse_json_block` strips fences / grabs `{...}` |
| Server never ready | capture skipped, review proceeds |
| Docker missing | early RuntimeError with install hint |
| Cannot approve own PR | GitHub fallback → plain issue comment |
