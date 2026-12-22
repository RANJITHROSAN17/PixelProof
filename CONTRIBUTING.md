# Contributing to Proof

Thanks for helping build the open standard for evidence-grounded code review.

## Development setup

```bash
git clone https://github.com/<you>/proof.git
cd proof
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
pytest                      # 95 tests, fully offline (incl. mocked-model e2e)
python scripts/check_views.py  # landing views       53 checks
python scripts/check_ui.py     # landing UI flows    80 checks
python scripts/check_audit.py  # full option audit   48 checks
ruff check --select E9,F63,F7,F82 src tests scripts  # real errors only
python scripts/e2e_mock.py ../proof-demo-app   # full pipeline, model mocked
```

`proof-demo-app` is the companion demo repo (clean `main` + broken `fix/mobile-nav`).

## Ground rules

1. **One inference path.** Model calls live only in `src/proof/nebius.py`
   against Nebius Token Factory. No fallback providers.
2. **Evidence over opinion.** New review signals must carry measurable
   evidence (a diff line, test output, or a pixel measurement).
3. **Failures are evidence.** The pipeline must always reach step 5/5 —
   red tests, missing screenshots, and GitHub errors degrade into review
   content or warnings, never crashes mid-demo.
4. **Tests for anything measurable.** pdiff, prompt assembly, JSON parsing,
   markdown rendering, executors — all offline-testable, all tested.
5. **Keep the packet small.** Cap pairs (`MAX_MODEL_PAIRS`), diff size
   (`MAX_DIFF_CHARS`), and log tails. Cost per review is a feature.

## Adding a signal (example: axe-core accessibility scan)

1. Collect it in a pipeline step → write raw output to `runs/<id>/`.
2. Feed it to `build_prompt()` as a new evidence section.
3. Extend the JSON schema + `render_markdown()`.
4. Add an offline test with a fixture — no network in tests.

## PR etiquette

- Small, explainable PRs; link the issue.
- **All four gates green** — CI (`.github/workflows/ci.yml`) runs them on
  every PR: `pytest`, `scripts/check_views.py`, `scripts/check_ui.py`,
  `scripts/check_audit.py`, plus the pyflakes-tier ruff check.
- No fabricated data or UI: every surface renders real or honestly-labeled
  content (snapshot/mock states must say so).
- Don't commit `runs/`, `.env`, or screenshot artifacts.

## Reporting security issues

Please report privately (repo Security tab) — Proof runs untrusted PR code
in sandboxes; treat executor escapes seriously.
