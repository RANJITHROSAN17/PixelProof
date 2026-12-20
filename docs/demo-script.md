# Demo script — 3-minute YouTube storyboard

Judges have ~60 seconds of real attention (Parth's rule #4). Structure: **hook in 15s, magic in 30s, depth by 90s, close at 180s.**

Total: ≤ 3:00. Record at 1080p, narrate over screen capture, keep terminal font ≥ 18px.

---

## 0:00–0:15 — The hook (one line + pain)

**Visual:** split screen — left: a wall of "LGTM 👍" comments on a PR; right: a real broken mobile screenshot.
**Narration:**
> "Every AI code reviewer reads your diff. None of them ever *run* your code. So they all miss this." *(gesture at broken phone screen)*
> "Meet Proof — the PR reviewer that runs your pull request, **sees** what changed, and posts the evidence."

**On-screen text:** `proof` — the PR reviewer that runs your code and sees it.

## 0:15–0:45 — The magic (live, uncut)

**Visual:** open a deliberately broken PR (e.g. `fix/redesign` where the header CSS breaks at 390px). Show real terminal:

```bash
proof review-pr your-org/demo-app --pr 7
```

Let the stage-by-stage log scroll live:
`1/5 computing diff → 2/5 installing + testing in Docker → 3/5 capturing before/after screenshots → 4/5 reviewing with Nemotron 3.5 Super VL on Nebius Token Factory → 5/5 publishing`.

**Narration:**
> "It clones both sides, installs and tests the branch in a sandbox, boots the app and screenshots every route on desktop *and* mobile — then hands all of it to Nemotron 3.5 Super VL, running on Nebius Token Factory."

*(Speed this section up 2× in edit if it exceeds 30s; do NOT cut the model call — that's the Nebius proof point.)*

## 0:45–1:30 — The payoff (the posted review)

**Visual:** GitHub PR page — the Proof review appears with:
- ✅/⛔ verdict + 2-sentence summary
- 🔴 issue citing `src/Header.css` with evidence
- 👀 visual regression: `/ · mobile — logo overlaps hamburger (confidence 92%)`
- embedded **BASE → HEAD** screenshot pair
- footer: `nvidia/Nemotron-3.5-Super-VL: 1 call, … ~$0.004`

**Narration:**
> "Every claim is grounded: a diff line, a test result, or a screenshot pair. Here it caught a mobile-only overlap a text-only reviewer would miss — and it cost four-tenths of a cent."

## 1:30–2:15 — How it works (architecture)

**Visual:** animated architecture diagram (from `docs/architecture.md`), highlight the Nebius box.

**Narration (hit the required Nebius/NVIDIA disclosure):**
> "All inference goes directly to the Nebius Token Factory API — OpenAI-compatible — using model `nvidia/Nemotron-3.5-Super-VL`, hosted by Nebius, 120 billion parameters with 12 billion active. No routers, no other providers. The sandbox is plain Docker, so the whole pipeline runs anywhere: laptop, CI, or a Nebius AI Cloud VM."

Show `proof smoke` output listing Nemotron models + one live Token Factory call.

## 2:15–2:45 — It fits real workflows

**Visual:** drop `proof.yml` + `proof.toml` into a fresh repo; open a PR from the GitHub UI; review posts automatically (record this once).

**Narration:**
> "Drop two files into any repo and every pull request gets reviewed — diff, tests, and screenshots — with zero servers. Target repos describe themselves in proof.toml: how to install, test, and which routes matter."

## 2:45–3:00 — Close

**Visual:** the one-line pitch on black + repo URL + license badge.
**Narration:**
> "Proof — it ran your PR, and here's the screenshot proving it broke mobile. Open source under MPL 2.0 — free to use, impossible to close. Try it today."

---

### Production checklist

- [ ] Demo repo prepared: one clean PR (praise-worthy) + one broken PR (visual regression)
- [ ] `proof smoke` recording with visible Token Factory response
- [ ] Screen recording of GitHub review appearing (wait for it — don't cut)
- [ ] Architecture diagram animation (10–15s)
- [ ] Captions burned in; final upload set to **Public**, ≤ 3:00
- [ ] Audio explicitly names Nebius Token Factory + Nemotron 3.5 Super VL (required by rules)
