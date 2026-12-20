# PLAN.md — build milestones (3 months to 12 Mar 2027)

Ruleset: Parth's "How to find hackathon winning ideas" applied to Proof.
Judging criteria in brackets: **[Tech] [Presentation] [Impact] [Idea]**

---

## The idea in one line (rule #4: explainable in 1 line)

> **Proof — the PR reviewer that runs your code and sees it.**
> (If explaining the *problem* takes >30s: "AI reviewers read diffs but never run or look at the code.")

**Why it wins [Idea]:** non-obvious use of the organiser's tech (rule #3) —
Nemotron 3.5 Super VL's *vision* is the differentiator, not text generation.
**Real audience [Impact]:** every dev team; review latency is a known tax.
**Demo magnet:** broken-mobile screenshot appears inside 30 seconds [Presentation].

---

## Phase 0 — accounts & proof of connectivity (Week 1) ✅ DONE

- [x] Repo scaffold: pipeline, CLI, tests, docs (`pip install -e ".[dev]" && pytest`)
- [x] Full offline e2e validated: demo-app, tests green, 18.25% mobile regression
      caught, desktop pair filtered below noise floor (`scripts/e2e_mock.py`)
- [x] Executors: local + docker (auto-detect), ssh-ready · pdiff pre-filter · masking
- [x] ProofBench measure stage: precision 100% / recall 100% (eval/)
- [x] Docs: competitive analysis, submission draft, demo storyboard, landing page
- [ ] **Token Factory API key in .env → `proof smoke` live** (user action)
- [ ] **Nebius Builder Program** account approved, Token Factory API key created
- [ ] `proof smoke` passes end-to-end (models list + one live call)
- [ ] Sign up for **Tavily** ($25 credits) and **Composio** (free tier) — unlock partner tracks (rule: free money + extra prize tracks)
- [x] Public GitHub repo with MPL-2.0 LICENSE visible in About section (submission requirement) — MIT → MPL-2.0 upgrade for anti-clone protection

## Phase 1 — the core loop works on a real PR (Weeks 2–3) [Tech]

- [x] Demo target built: `proof-demo-app` (clean main + broken fix/mobile-nav,
      stdlib-only, works with local executor)
- [ ] First LIVE review with the real model (needs API key): `proof review-local ../proof-demo-app --base main --head fix/mobile-nav`
- [ ] `proof review-pr` on a real PR of that app → diff + tests + screenshots + JSON review
- [ ] Hand-tune the prompt: kill false-positive "visual regressions" (evidence discipline)
- [ ] Artifacts branch upload + image embedding verified on GitHub
- [ ] Budget check: keep full review **under $0.02** and **under 3 minutes**

## Phase 2 — reliability & scale (Weeks 4–6) [Tech]

- [ ] Failure paths: build failure → clear short-circuit review; flaky server → skip capture gracefully (already designed; now *test* it)
- [ ] GitHub Actions workflow dogfooded on ≥3 different repos
- [ ] Webhook server + `cloudflared` for hosted demo
- [ ] (stretch) **Nebius AI Cloud** preemptible VM as remote sandbox executor — the "both products" bonus
- [ ] (stretch) **Composio** GitHub toolkit posting path — Best Use of Composio track
- [ ] (stretch) **Tavily** CVE lookup for changed dependencies — Best Use of Tavily track

*Scope guard (rule #3: simple is beautiful): stretches only after core is flawless.
Never bolt on a sponsor product that isn't the heart of the project.*

## Phase 3 — packaging & story (Weeks 7–9) [Presentation] [Impact]

- [ ] README with GIF of a live review (first screen must sell in 5s)
- [ ] `docs/` complete: architecture, Nebius usage, demo script
- [ ] Landing page (single static page is fine) OR rely on repo URL (CLI/agents may submit repo URL per rules)
- [ ] Impact evidence: run Proof on 2–3 real open-source PRs, screenshot what it caught
- [ ] Collect 10 cold runs: median latency, median cost, false-positive rate → put numbers in README

## Phase 4 — demo video & submission (Weeks 10–12) [Presentation]

- [ ] Record per `docs/demo-script.md` (hook 15s → magic 30s → payoff → Nebius disclosure)
- [ ] YouTube upload, public, ≤3:00, captions
- [ ] Submission form: partner technologies selected (NVIDIA ✓, Tavily/Composio if used)
- [ ] Feedback questions drafted (Nebius + partner experience)
- [ ] **Submit ≥3 days before 12 Mar 2027 1:30am GMT+5:30**

---

## Kill criteria / pivot triggers (rule #1 + #5: be honest early)

| Signal | Action |
|---|---|
| Screenshots prove too flaky across repos after Phase 1 | Pivot to diff+tests-only "Proof lite" and lead with test forensics |
| VL model hallucinates regressions >20% after prompt tuning | Constrain: only report pairs with computed pixel-diff > threshold (pre-filter with Pillow), VL explains *what* changed |
| Another team ships identical "visual PR reviewer" before Jan | Add the differentiator early: multi-route video capture (record 3s scroll) as evidence |

## Team note (solo, 20h/week)

Rule from Parth's own reply: *"experiment with multiple ideas, cost of building is cheap, stick to the one that looks promising."* Phase 0–1 gate = **the only go/no-go**: if the core loop doesn't wow you by end of Week 3, revisit the candidate list (Hisaab, Seen) — everything built so far (Nebius client, sandbox, capture, review renderer) transfers.
