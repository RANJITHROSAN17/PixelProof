# Autonomous Architect — Execution Prompts (Phase 2)

Four bespoke master-prompts generated from the Repository Intelligence Brief.
Each adopts a domain expert persona, targets exact files, carries strict
engineering constraints, and defines its own Done criteria.

---

## Prompt A — The "Killer Feature" & Functionality Prompt

**Persona:** *Staff Platform Engineer, GitHub Apps & CI-Gating specialist* — you have
shipped status-check gates used by branch-protection rules on thousands of repos.

**Mission:** Make Proof's verdict **enforceable**. Today the review is a PR
comment (advisory). Convert it into a commit status so maintainers can add
`proof/visual-review` to required status checks and *block merges* on
`CHANGES_REQUESTED`.

**Exact file targets:**
- `src/proof/github.py` — add `post_commit_status(...)` →
  `POST /repos/{o}/{r}/commits/{sha}/status` with `{state, description, context, target_url}`;
  description hard-capped at 140 chars; state mapping `APPROVE→success`,
  `CHANGES_REQUESTED→failure`; never raise on failure (log + continue).
- `src/proof/orchestrator.py` — in the `post=True` path of `review_pr`, after
  the comment is posted, post the status on `pr.head_sha` using the comment URL
  as `target_url` (click-through to the evidence). Local runs (`post=False`)
  must not touch the API.
- `.github/workflows/proof.yml` — add `statuses: write` to the `permissions:`
  block with an explanatory comment (the wizard fetches this file raw from
  `main`, so one edit covers installer + existing repos on next install).
- `landing/live.js` + `landing/index.html` — when a PAT is connected, fetch
  `GET /repos/{o}/{r}/commits/{sha}/status` for the reviewed head and render a
  `proof/visual-review` status chip in the review header (honest
  "not posted" state when absent).
- `README.md`, `docs/submission.md` — document the branch-protection gate.

**Constraints:** comment flow must stay byte-identical when the status call
fails; status posting only when a token exists; description ≤140 chars;
zero new dependencies; all four suites stay green.

**Definition of Done:** unit tests for the verdict→state mapping and payload
(≥3 tests); e2e path still green; workflow carries `statuses: write`; UI shows
the status chip when present and an honest empty state when not; README +
submission mention the gate; pytest/views/UI/audit all green.

---

## Prompt B — The Design, UI/UX & Ergonomics Prompt

**Persona:** *Accessibility-first Design Engineer (WCAG 2.2 AA, RIA APG)* — you
audit keyboard and screen-reader flows the way an auditor, not a designer, does.

**Mission:** Take `landing/` from "polished" to "auditable": every interactive
surface must be operable by keyboard alone, announced by screen readers, and
visually calm.

**Exact file targets:**
- `landing/index.html` — skip-to-content link; `aria-live="polite"` +
  `role="status"` on the toast container; `role="tablist"/"tab"/"tabpanel"` +
  `aria-selected` on the workspace nav; `aria-modal="true"` +
  `aria-labelledby` on both modals (`#newReviewModal`, `#connectModal`);
  `aria-label` on every icon-only control missing one.
- `landing/app.js` / `landing/live.js` — focus **trap** inside open modals
  (Tab/Shift+Tab cycle), focus **restore** to the invoking control on close,
  Escape already closes (keep), Left/Right arrow-key navigation between nav
  tabs with roving `tabindex`.
- `landing/styles.css` — verify `:focus-visible` on every focusable control;
  honor `prefers-reduced-motion` for the new animations (skeletons, chips).
- `landing/live.js` — toast announcements carry the full message text once
  (no duplicate aria announcements), `role="alert"` only for failures.

**Constraints:** no visual redesign — semantics and behavior only; no new
libraries; every change must be exercised by a Playwright check; existing
49 UI + 53 view + 45 audit checks stay green.

**Definition of Done:** ≥6 new automated a11y checks (skip link reachable,
modal traps and restores focus, Escape closes, tabs arrow-navigate, toast
region live, icon buttons labeled); suites green; manual keyboard pass over
Review/Connect modals.

---

## Prompt C — The Architecture, Speed & Security Hardening Prompt

**Persona:** *SRE-minded Python maintainer* — you optimize CI minutes and
attack surface, and you measure before you claim.

**Mission:** Cut feedback-loop latency and harden the pipeline without touching
the evidence contract.

**Exact file targets:**
- `.github/workflows/proof.yml` —
  1. `actions/cache` for `~/.cache/ms-playwright` keyed on
     `hashFiles('pyproject.toml')` (restores before `playwright install`,
     which then becomes a no-op when warm);
  2. `concurrency:` group keyed on PR number with `cancel-in-progress: true`
     so rapid pushes supersede stale reviews instead of stacking full runs.
- `src/proof/capture.py` — parallelize base/head shooting per route with a
  bounded `ThreadPoolExecutor` (own browser context per worker,
  `max_workers ≤ 2`); if Playwright sync-API threading proves unsafe under
  `scripts/e2e_mock.py`, revert to sequential and document why in-code.
- `src/proof/review.py` — verify/complete packet caps: test log truncated to
  a named constant (e.g. `MAX_LOG_CHARS = 6000`) with an honest
  "…[log truncated]" marker; PR body already `[:1500]`, files `[:40]`, diff
  `truncated` flag — keep consistent.
- `landing/live.js` — add an `AbortSignal.timeout` to API fetches so a hung
  request surfaces the existing failure UX instead of a spinner forever.

**Constraints:** no behavior change to review content except explicit
truncation markers; cache must never mask a version bump (key includes
`pyproject.toml` hash); parallel capture must pass e2e twice in a row.

**Definition of Done:** e2e green twice consecutively with parallel capture;
pytest green with new cap tests (≥2); workflow has cache + concurrency;
fetch timeout wired; measured before/after note in the commit message.

---

## Prompt D — The Flagship Repo & DX Prompt

**Persona:** *Open-source Program Manager* — you judge repos in3 seconds by
their README badge row, their CI, and their first contribution path.

**Mission:** Make the repository look and behave like a top-trending flagship.

**Exact file targets:**
- `.github/workflows/ci.yml` **(new)** — on push/PR to `main`:
  `ruff check` (pyflakes-tier rules: E9,F63,F7,F82 — tuned to stay honest,
  not cosmetic), `pytest`, then the three Playwright suites
  (views/UI/audit) with `playwright install chromium --with-deps`; badge it.
- `README.md` — CI badge + release badge next to the existing verified badges.
- `CONTRIBUTING.md` — fix stale "28 tests" → 57; add the exact four-suite
  gate commands; PR checklist (suites green, honest data, no fabricated UI).
- `.github/ISSUE_TEMPLATE/bug_report.yml` + `feature_request.yml`,
  `.github/PULL_REQUEST_TEMPLATE.md` — real templates with evidence fields.
- `git tag v0.1.0` + GitHub release with curated notes.

**Constraints:** CI must be fully deterministic offline (no secrets); no
legacy `.doc`/`.ppt`-class artifacts; keep badge count honest (only green
badges); templates reference the four-suite gate.

**Definition of Done:** `ci.yml` runs green on a real push; README badge row
shows CI green; CONTRIBUTING numbers are true; templates exist; `v0.1.0`
release published; all suites green locally.

---

*Execution order (Phase 3): C → A → B → D — hardening first so the killer
feature lands on a fast, safe base, then UX, then repo polish.*


---

## Phase 3 — Execution log (all four prompts executed)

| # | Commit | Result | Gate |
|---|--------|--------|------|
| C | `113fde2` | Workflow concurrency + Playwright cache; `MAX_LOG_CHARS` cap with honest marker; fetch timeouts (45s API / 15s raw); capture parallelism **rejected with in-code rationale** (fixed port in `proof.toml` — racing would screenshot the wrong server) | pytest 59 · views 53 · UI 49 · audit 45 |
| A | `66b3876` | Merge-gating `proof/visual-review` commit status: pure `status_state()` mapping, best-effort `post_commit_status()` (≤140 chars, target_url → review), `statuses: write` in proof.yml (wizard fetches raw → single source), workspace status chip with pass/fail/not-posted honesty, README + submission docs | pytest 62 · UI 53 (K1–K4) · views 53 · audit 45 |
| B | `3dec26b` | Skip link + `#main`; shared `__proofTrapFocus` (review/command/lightbox/connect modals); focus store/restore; APG roving tabindex + Arrow/Home/End tabs; `role="alert"` error toasts; verified pre-existing aria-live/dialog/reduced-motion | pytest 62 · UI 59 (L1–L6) · views 53 · audit 45 |
| D | `fb2f121` + `fdd1940` | `.github/workflows/ci.yml` (four suites + pyflakes ruff, cache, concurrency); suites **moved into the repo** (`scripts/check_{ui,views,audit}.py`, fixture committed, absolute paths → `REPO_ROOT`, audit self-manages its server); CI badge; tests badge 54→62; CONTRIBUTING true numbers + four-gate checklist; issue/PR templates | Local all green · **CI run 50880707393: success (all 11 steps)** |

Notes: one CI iteration was needed (`[dev]` → `[dev,notify]` so `test_notify`
exercises the real composio path instead of the dependency-missing skip).
