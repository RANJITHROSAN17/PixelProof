## What and why

<!-- The problem this solves, in one paragraph. Evidence over opinion. -->

## Evidence

<!-- How you verified it: suite results, before/after numbers, screenshots. -->

## Checklist

- [ ] `python -m pytest tests -q` green (62 tests, offline)
- [ ] `python scripts/check_views.py` green (53)
- [ ] `python scripts/check_ui.py` green (59)
- [ ] `python scripts/check_audit.py` green (45)
- [ ] `ruff check --select E9,F63,F7,F82 src tests scripts` clean
- [ ] No fabricated data or UI — every surface renders real or honestly-labeled content
- [ ] Secrets stay server-side / in `.env` (never in code, commits, or the browser)
- [ ] New measurable signals carry evidence (diff line, test output, or pixel measurement)
