"""Screenshot capture: base vs head, before/after pairs.

Pipeline per ref: start app → mask dynamic regions → screenshot every
route × viewport → stop app. Pairs are then *measured* with pdiff.py:
below the noise floor they never reach the model; above it they arrive
with a change ratio + bounding box as hard evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .pdiff import PDiffStats, compare
from .sandbox import Executor, ProofConfig

VIEWPORTS = {
    "desktop": {"width": 1280, "height": 800},
    "mobile": {"width": 390, "height": 844},
}

# Cap on pairs sent to the model — controls token spend (rule: simple is beautiful).
MAX_MODEL_PAIRS = 6

# Always mask these: nothing useful differs here between two runs of the same app.
BUILTIN_MASK_SELECTORS = [
    "[data-proof-mask]",
    ".timestamp",
    "[class*='timestamp' i]",
    "[class*='spinner' i]",
    "[aria-busy='true']",
]


@dataclass
class ScreenshotPair:
    route: str
    viewport: str
    base: Path
    head: Path
    stats: PDiffStats | None = None


@dataclass
class CaptureReport:
    pairs: list[ScreenshotPair] = field(default_factory=list)        # sent to model
    unchanged: list[ScreenshotPair] = field(default_factory=list)    # measured, below floor
    skipped_reason: str = ""

    @property
    def images(self) -> list[Path]:
        out: list[Path] = []
        for p in self.pairs:
            out += [p.base, p.head]
        return out

    @property
    def all_pairs(self) -> list[ScreenshotPair]:
        return self.pairs + self.unchanged


def _shoot(
    executor: Executor, cfg: ProofConfig, out_dir: Path
) -> dict[str, Path]:
    """Start server, screenshot every route × viewport, stop server."""
    from playwright.sync_api import sync_playwright

    out_dir.mkdir(parents=True, exist_ok=True)
    handle = executor.start_server(cfg)
    shots: dict[str, Path] = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for vp_name, vp in VIEWPORTS.items():
                ctx = browser.new_context(viewport=vp, device_scale_factor=1)
                page = ctx.new_page()
                for route in cfg.routes:
                    url = f"http://127.0.0.1:{cfg.port}{route}"
                    # SPAs with websockets never reach networkidle — fall back.
                    try:
                        page.goto(url, wait_until="networkidle", timeout=15_000)
                    except Exception:  # noqa: BLE001
                        page.goto(url, wait_until="load", timeout=30_000)
                        page.wait_for_timeout(1200)
                    _apply_masks(page, cfg)
                    page.wait_for_timeout(400)  # let masks paint
                    fname = (
                        route.strip("/").replace("/", "_") or "root"
                    ) + f"__{vp_name}.png"
                    path = out_dir / fname
                    page.screenshot(path=str(path), full_page=False)
                    shots[f"{route}|{vp_name}"] = path
                ctx.close()
            browser.close()
    finally:
        executor.stop_server(handle)
    return shots


def _apply_masks(page, cfg: ProofConfig) -> None:
    selectors = BUILTIN_MASK_SELECTORS + list(cfg.mask_selectors)
    if not selectors:
        return
    js = """
    (sels) => {
      for (const sel of sels) {
        try {
          document.querySelectorAll(sel).forEach(el => {
            el.style.visibility = 'hidden';
          });
        } catch (e) { /* invalid selector — skip */ }
      }
    }
    """
    try:
        page.evaluate(js, selectors)
    except Exception:  # noqa: BLE001 — masking is best-effort
        pass


def capture_pairs(
    base_wt: Path,
    head_wt: Path,
    cfg: ProofConfig,
    run_dir: Path,
    executor_factory,
) -> CaptureReport:
    """Capture base+head screenshots, measure every pair, split into
    model-worthy (changed) vs noise-floor (unchanged).

    executor_factory(worktree) -> Executor  (injectable for tests / ssh).
    """
    if not cfg.dev:
        return CaptureReport(skipped_reason="no dev command — diff+tests only")

    # Sequential BY DESIGN (measured, not lazy): each side's `dev` command
    # binds the FIXED port from proof.toml (demo-app: `http.server 5173`).
    # Two worktrees cannot serve concurrently without port negotiation the
    # config model doesn't have — racing them risks shooting the WRONG
    # server. Feedback-loop speed lives in the workflow instead: warm
    # Playwright cache + concurrency group (see .github/workflows/proof.yml).
    try:
        base_shots = _shoot(
            executor_factory(base_wt), cfg, run_dir / "shots" / "base"
        )
        head_shots = _shoot(
            executor_factory(head_wt), cfg, run_dir / "shots" / "head"
        )
    except Exception as e:  # noqa: BLE001 — capture is best-effort evidence
        return CaptureReport(skipped_reason=f"screenshot capture failed: {e}")

    report = CaptureReport()
    for key in sorted(set(base_shots) & set(head_shots)):
        route, viewport = key.split("|")
        pair = ScreenshotPair(
            route=route,
            viewport=viewport,
            base=base_shots[key],
            head=head_shots[key],
        )
        try:
            pair.stats = compare(pair.base, pair.head)
        except Exception as e:  # noqa: BLE001 — unreadable image → include anyway
            report.pairs.append(pair)
            continue
        if pair.stats.changed:
            report.pairs.append(pair)
        else:
            report.unchanged.append(pair)

    # deterministic priority: biggest measured change first
    report.pairs.sort(
        key=lambda p: (p.stats.ratio if p.stats else 1.0), reverse=True
    )
    if len(report.pairs) > MAX_MODEL_PAIRS:
        report.unchanged += report.pairs[MAX_MODEL_PAIRS:]
        report.pairs = report.pairs[:MAX_MODEL_PAIRS]

    if not report.pairs and report.unchanged:
        report.skipped_reason = (
            f"{len(report.unchanged)} pair(s) captured, all below noise floor "
            "— no measurable visual change"
        )
    elif not report.pairs and not report.unchanged:
        report.skipped_reason = "no overlapping screenshots captured"
    return report
