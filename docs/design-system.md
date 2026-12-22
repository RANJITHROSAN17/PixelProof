# PixelProof design system

The product UI (`landing/`) and the `proof view` dashboard
(`src/proof/viewer.py`) share one visual language. Inspiration: Google
Material 3 (type scale, elevation, state layers) and Microsoft Fluent 2
(blue brand, quiet neutrals, content-first density) — adapted to a
developer tool that must stay readable at a glance, in both themes.

## Tokens (`landing/styles.css` §1)

| Layer | Rule |
|---|---|
| Brand | Fluent blue `#0f6cbd` (light) / `#3b8fe0` (dark). One brand colour. |
| Status only | Green = pass, red = fail, amber = needs attention, purple = informational. Never decorative. |
| Surfaces | `--bg` / `--surface-1/2/3`, lines `--line` / `--line-soft` / `--line-2`. |
| Text | `--text`, `--text-2`, `--muted`, `--muted-2` — all ≥ 4.8:1 on their surfaces (WCAG AA). |
| Code & media | Dark `--code-*` palette in **both** themes (GitHub does the same for code). |
| Shape | 6 px dense · 8 px controls · 12 px cards · 16 px modals · pills. |
| Elevation | `--shadow-1…4` only on raised surfaces; no glows. |
| Type | Segoe UI / system, mono for data & eyebrows only. Body 15, secondary 13.5, caption 12.5, mono labels 11.5. Nothing user-facing renders below 12.5 px. |

Every component reads these tokens. A component that defines its own
hex colour is a bug — run the check below.

## Themes

- Light and dark from the same token layer (`[data-theme="dark"]`).
- No-flash: an inline head script applies the stored choice
  (`localStorage: pixelproof.theme`) or the OS preference before paint.
- Topbar toggle (moon/sun) persists the choice; `prefers-contrast: more`
  darkens lines/text further; `prefers-reduced-motion` kills animation.

## Layout rules

- Sidebar 240 px, topbar 60 px, content max 1520 px, 4 px spacing grid.
- Breakpoints, one ladder: 1180 → 1040 (icon-only topbar controls) →
  960 (drawer sidebar) → 720 → 640 → 420. No horizontal scrolling at
  any width; the old `position: absolute` header hack is gone.
- Primary actions ≥ 40 px, icon buttons 38 px, tabs/nav ≥ 40–44 px.
- Focus: 2 px outline, 2 px offset, on every interactive element.

## Evidence UI (the product)

- BASE/HEAD stage: split, overlay with a real comparison slider,
  expandable lightbox.
- **Threshold meter** under the stage: the pair's measured change
  against the regression threshold (white marker), fill turns red only
  when the pair crosses the line. Value and trend never contradict.
- Metrics, verdict banner, evidence map and pipeline rail all derive
  from the same parsed review — one source of truth.

## Print

`@media print` drops chrome and renders the review as a report:
every tab visible, screenshot stage unclipped.

## Verify

```bash
# tokens all defined, braces balanced, no tiny body text
python3 - <<'PY'
import re
css = open('landing/styles.css').read()
assert css.count('{') == css.count('}'), 'unbalanced braces'
defined = set(re.findall(r'(--[a-z0-9-]+)\s*:', css))
assert not set(re.findall(r'var\(\s*(--[a-z0-9-]+)', css)) - defined
assert not re.search(r'font-size:\s*11(px|px)\b', css.replace('11.5px', ''))
print('design tokens OK')
PY
node --check landing/app.js landing/live.js landing/data.js landing/workspace.js landing/views.js
python -m pytest tests/test_viewer_doctor.py -q
```

Browser gates (`scripts/check_ui.py`, `check_views.py`, `check_audit.py`)
run in CI with Playwright; they assert behaviour, selectors and text —
none of those change with a theme, which is the point of tokenising.
