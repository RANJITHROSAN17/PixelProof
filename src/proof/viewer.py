"""Run dashboard: turns a run directory into a self-contained HTML page.

Every pipeline run now writes meta.json + index.html, so `proof view`
can serve a product-grade review page (verdict, measured screenshot
pairs side-by-side, diff, tests, cost) with zero extra dependencies.
Shares the PixelProof design tokens with the landing workspace
(Fluent-blue brand, status-only colour, one type scale) and escapes
every interpolated value — run artifacts are untrusted input.
"""

from __future__ import annotations

import html
import json
import time
from pathlib import Path
from typing import Any

SEV_META = {
    "high": ("High", "#c41e27", "#fdecec"),
    "medium": ("Medium", "#8a5b00", "#fff3da"),
    "low": ("Low", "#6437c8", "#efebfc"),
}
VERDICT_STYLE = {
    "approve": ("#13744b", "#e6f4ec", "Proof approves this PR"),
    "request_changes": ("#c41e27", "#fdecec", "Proof requests changes"),
    "comment": ("#0f6cbd", "#e6f0f9", "Proof has notes"),
}

CSS = """
:root {
  --ink: #14202e; --ink-2: #33475c; --muted: #55677d; --muted-2: #61748a;
  --bg: #f3f5f8; --card: #ffffff; --line: #d3dbe4; --line-soft: #e3e8ee;
  --brand: #0f6cbd; --brand-soft: #e6f0f9;
  --green: #13744b; --green-soft: #e6f4ec;
  --red: #c41e27; --red-soft: #fdecec;
  --amber: #8a5b00; --amber-soft: #fff3da;
  --code-bg: #0d1117; --code-text: #d8dee8; --code-muted: #8b98ab; --code-line: #262f3f;
  --sans: "Segoe UI", system-ui, -apple-system, Roboto, sans-serif;
  --mono: ui-monospace, "Cascadia Mono", "Segoe UI Mono", Consolas, monospace;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: var(--sans); background: var(--bg); color: var(--ink); line-height: 1.55; padding: 32px 20px 72px; -webkit-font-smoothing: antialiased; }
.wrap { max-width: 1060px; margin: 0 auto; }
header.top { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; margin-bottom: 20px; }
.brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 16px; letter-spacing: -.3px; }
.brand-mark { display: grid; grid-template-columns: repeat(2, 8px); grid-template-rows: repeat(2, 8px); gap: 3px; }
.brand-mark i { display: block; border-radius: 2.5px; background: var(--brand); }
.brand-mark i:nth-child(2) { opacity: .72; } .brand-mark i:nth-child(3) { opacity: .45; }
.brand-mark i:nth-child(4) { background: var(--green); }
.verdict-pill { display: inline-flex; align-items: center; gap: 7px; padding: 8px 14px; border-radius: 999px; border: 1px solid currentColor; font-weight: 650; font-size: 14px; }
.meta { color: var(--muted); font-size: 13.5px; margin-top: 6px; }
h1 { font-size: 26px; letter-spacing: -.6px; font-weight: 650; }
.sub { color: var(--muted); font-size: 13.5px; margin-top: 6px; font-family: var(--mono); }
.summary { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 18px 20px; margin: 20px 0; font-size: 15.5px; line-height: 1.65; box-shadow: 0 1px 2px rgba(20,32,46,.06); }
h2 { font-size: 17px; margin: 28px 0 12px; letter-spacing: -.2px; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.stat { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 15px 16px; }
.stat .k { color: var(--muted); font-size: 12.5px; font-weight: 600; text-transform: uppercase; letter-spacing: .08em; }
.stat .v { font-size: 19px; font-weight: 700; margin-top: 5px; font-family: var(--mono); }
.stat .v .sub2 { font-size: 12.5px; color: var(--muted-2); font-weight: 400; }
.issue { background: var(--card); border: 1px solid var(--line); border-left: 4px solid var(--red); border-radius: 12px; padding: 15px 17px; margin-bottom: 10px; }
.issue h3 { font-size: 15px; }
.issue .loc { color: #6437c8; font-family: var(--mono); font-size: 12.5px; font-weight: 400; }
.issue p { color: var(--muted); font-size: 13.5px; margin-top: 7px; }
.issue p b { color: var(--ink-2); }
.sev { display: inline-block; padding: 3px 8px; border-radius: 5px; font: 600 11.5px/1 var(--mono); text-transform: uppercase; letter-spacing: .06em; margin-left: 8px; vertical-align: 2px; }
.pair { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 16px; margin-bottom: 16px; }
.pair-head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 13px; }
.pair-head .route { font-weight: 650; }
.measure { font-family: var(--mono); font-size: 12.5px; background: var(--brand-soft); border: 1px solid var(--brand); color: var(--brand); padding: 6px 10px; border-radius: 999px; }
.shots { display: grid; grid-template-columns: 1fr 1fr; gap: 13px; }
.shots figure { margin: 0; }
.shots img { width: 100%; border-radius: 8px; border: 1px solid var(--line); display: block; background: #fff; }
.shots figcaption { text-align: center; font-size: 13px; margin-top: 8px; color: var(--muted); font-weight: 600; }
.add { color: var(--green); } .del { color: var(--red); }
table { width: 100%; border-collapse: collapse; font-size: 13.5px; background: var(--card); border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
th, td { padding: 10px 13px; text-align: left; border-bottom: 1px solid var(--line-soft); }
th { background: var(--brand-soft); color: var(--ink-2); font-size: 12.5px; font-weight: 600; }
tr:last-child td { border-bottom: none; }
td.num { font-family: var(--mono); }
details { margin-top: 8px; }
summary { cursor: pointer; color: var(--brand); font-weight: 600; font-size: 14px; padding: 6px 0; }
pre { background: var(--code-bg); color: var(--code-text); border: 1px solid var(--code-line); border-radius: 12px; padding: 16px 18px; overflow-x: auto; font-size: 12.5px; line-height: 1.7; font-family: var(--mono); white-space: pre-wrap; word-break: break-word; }
footer { margin-top: 38px; color: var(--muted); font-size: 13px; border-top: 1px solid var(--line-soft); padding-top: 16px; display: flex; gap: 14px; flex-wrap: wrap; align-items: center; }
footer code { font-family: var(--mono); font-size: 12.5px; }
@media (max-width: 640px) { .shots { grid-template-columns: 1fr; } h1 { font-size: 22px; } }
"""


def esc(value: Any) -> str:
    """Escape any untrusted run artifact for interpolation into HTML."""
    return html.escape(str(value), quote=True)


def _load(run_dir: Path, name: str, default: Any) -> Any:
    p = run_dir / name
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def write_run_page(run_dir: Path) -> Path:
    """Render runs/<id>/index.html from the run's own artifacts."""
    run_dir = run_dir.resolve()
    review = _load(run_dir, "review.json", {})
    meta = _load(run_dir, "meta.json", {})

    verdict = str(review.get("verdict", "comment")).lower()
    color, bg, title = VERDICT_STYLE.get(verdict, VERDICT_STYLE["comment"])

    tests = meta.get("tests", {})
    diff = meta.get("diff", {})
    usage = meta.get("usage", {})
    capture = meta.get("capture", {})
    files = diff.get("files", [])

    stats_html = f"""
    <div class="grid">
      <div class="stat"><div class="k">Verdict</div>
        <div class="v" style="color:{esc(color)}">{esc(verdict.replace('_', ' '))}</div></div>
      <div class="stat"><div class="k">Tests</div>
        <div class="v" style="color:{esc('#13744b' if tests.get('ok') else '#c41e27')}">
          {esc('PASSED' if tests.get('ok') else 'FAILED')}
          <span class="sub2">({esc(tests.get('duration_s', '?'))}s)</span>
        </div></div>
      <div class="stat"><div class="k">Changed files</div>
        <div class="v">{len(files)}
          <span class="add">+{esc(diff.get('add', 0))}</span>
          <span class="del">-{esc(diff.get('del', 0))}</span></div></div>
      <div class="stat"><div class="k">Model cost</div>
        <div class="v" style="font-size:16px">
          ${esc(usage.get('estimated_cost_usd', '?'))}
          <span class="sub2">{esc(usage.get('input_tokens', '?'))}&darr; {esc(usage.get('output_tokens', '?'))}&uarr; tok</span>
        </div></div>
    </div>"""

    issues_html = ""
    issues = review.get("issues") or []
    if issues:
        issues_html = "<h2>Issues</h2>"
        for it in issues:
            sev_key = str(it.get("severity", "low")).lower()
            sev_label, sev_color, sev_bg = SEV_META.get(sev_key, SEV_META["low"])
            loc = f'<span class="loc"> {esc(it.get("file", ""))}</span>' if it.get("file") else ""
            issues_html += f"""
            <article class="issue">
              <h3>{esc(it.get('title', 'issue'))}
                  <span class="sev" style="color:{esc(sev_color)};background:{esc(sev_bg)}">{esc(sev_label)}</span>{loc}</h3>
              {f'<p><b>Evidence:</b> {esc(it.get("evidence", ""))}</p>' if it.get('evidence') else ''}
              {f'<p><b>Fix:</b> {esc(it.get("suggestion", ""))}</p>' if it.get('suggestion') else ''}
            </article>"""

    pairs_html = ""
    pairs = capture.get("pairs") or []
    if pairs:
        pairs_html = "<h2>Evidence — BASE &rarr; HEAD (measured)</h2>"
        for p in pairs:
            ratio = p.get("ratio")
            measure = p.get("stats_line") or (
                f"measured pixel change {ratio * 100:.2f}%" if isinstance(ratio, float) else ""
            )
            pairs_html += f"""
            <section class="pair">
              <div class="pair-head">
                <span class="route">{esc(p.get('route', '/'))} · {esc(p.get('viewport', ''))}</span>
                <span class="measure">{esc(measure)}</span>
              </div>
              <div class="shots">
                <figure><img src="{esc(p.get('base', ''))}" alt="BASE — before the change"/>
                  <figcaption>BASE (old code)</figcaption></figure>
                <figure><img src="{esc(p.get('head', ''))}" alt="HEAD — after the change"/>
                  <figcaption>HEAD (new code)</figcaption></figure>
              </div>
            </section>"""
    elif capture.get("skipped_reason"):
        pairs_html = f"<h2>Evidence</h2><p class='meta'>screenshots skipped — {esc(capture['skipped_reason'])}</p>"

    files_html = ""
    if files:
        rows = "".join(
            f"<tr><td>{esc(f.get('path', ''))}</td>"
            f"<td class='num add'>+{esc(f.get('add', 0))}</td>"
            f"<td class='num del'>-{esc(f.get('del', 0))}</td></tr>"
            for f in files[:30]
        )
        files_html = f"""
        <h2>Changed files</h2>
        <table><tr><th>path</th><th>+ add</th><th>− del</th></tr>{rows}</table>"""

    tests_log = (run_dir / "tests.log").read_text(encoding="utf-8")[-4000:] \
        if (run_dir / "tests.log").exists() else "(no test log)"
    diff_txt = (run_dir / "diff.patch").read_text(encoding="utf-8")[-6000:] \
        if (run_dir / "diff.patch").exists() else "(no diff)"

    created = meta.get("created_at") or time.strftime("%Y-%m-%d %H:%M:%S")
    title_txt = meta.get("title", "Proof review")
    labels = " · ".join(x for x in [meta.get("base_label"), meta.get("head_label")] if x)

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<meta name="color-scheme" content="light"/>
<title>PixelProof · {esc(title_txt)}</title><style>{CSS}</style></head>
<body><main class="wrap">
  <header class="top">
    <div>
      <div class="brand"><span class="brand-mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>PixelProof</div>
      <p class="meta">{esc(created)}{' · ' + esc(labels) if labels else ''}</p>
    </div>
    <span class="verdict-pill" style="color:{esc(color)};background:{esc(bg)}">{esc(title)}</span>
  </header>
  <h1>{esc(title_txt)}</h1>
  <p class="sub">{esc(meta.get('run_id', ''))}{' · ' + ' · '.join(f"{esc(c.get('route','/'))}·{esc(c.get('viewport',''))}" for c in pairs) if pairs else ''}</p>

  <section class="summary">{esc(review.get('summary', '(no summary)'))}</section>
  {stats_html}
  {issues_html}
  {pairs_html}
  {files_html}

  <h2>Test run</h2>
  <details {'open' if not tests.get('ok') else ''}>
    <summary>{esc('FAILED — show output' if not tests.get('ok') else 'show output')}</summary>
    <pre>{esc(tests_log)}</pre></details>

  <h2>Unified diff</h2>
  <details><summary>show diff</summary><pre>{esc(diff_txt)}</pre></details>

  <footer>
    <span>PixelProof · Nebius Token Factory</span>
    <code>{esc(usage.get('model', 'nvidia/Nemotron-3.5-Super-VL'))}</code>
    <span>{esc(usage.get('calls', 0))} call(s)</span>
    <span>MPL-2.0</span>
  </footer>
</main></body></html>"""

    out = run_dir / "index.html"
    out.write_text(doc, encoding="utf-8")
    return out


def latest_run(runs_root: Path | None = None) -> Path | None:
    root = (runs_root or Path("runs")).resolve()
    if not root.exists():
        return None
    runs = [p for p in root.iterdir() if p.is_dir() and (p / "review.json").exists()]
    if not runs:
        # accept any dir with shots even if review failed
        runs = [p for p in root.iterdir() if p.is_dir()]
    if not runs:
        return None
    return max(runs, key=lambda p: p.stat().st_mtime)


def serve(run_dir: Path, port: int = 8787, open_browser: bool = True) -> None:
    """Serve a single run directory over HTTP (blocking)."""
    import functools
    import http.server
    import threading
    import webbrowser

    run_dir = run_dir.resolve()
    if not (run_dir / "index.html").exists():
        write_run_page(run_dir)

    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(run_dir)
    )
    httpd = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    url = f"http://localhost:{port}/index.html"
    print(f"[proof] dashboard → {url}   (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[proof] dashboard stopped")
