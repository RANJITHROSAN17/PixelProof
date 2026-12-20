"""Run dashboard: turns a run directory into a self-contained HTML page.

Every pipeline run now writes meta.json + index.html, so `proof view`
can serve a product-grade review page (verdict, measured screenshot
pairs side-by-side, diff, tests, cost) with zero extra dependencies.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

SEV_ICON = {"high": "🔴", "medium": "🟡", "low": "🟢"}
VERDICT_STYLE = {
    "approve": ("✅", "#22c55e", "Proof approves this PR"),
    "request_changes": ("⛔", "#ef4444", "Proof requests changes"),
    "comment": ("💬", "#38bdf8", "Proof has notes"),
}

CSS = """
:root { --ink:#e2e8f0; --muted:#94a3b8; --bg:#0b1020; --card:#111831;
        --line:#1e2a4a; --brand:#4f46e5; }
* { box-sizing:border-box; margin:0; padding:0; }
body { font-family:"Segoe UI",system-ui,sans-serif; background:var(--bg);
       color:var(--ink); line-height:1.55; padding:34px 20px 70px; }
.wrap { max-width:1060px; margin:0 auto; }
.top { display:flex; justify-content:space-between; align-items:center;
       gap:14px; flex-wrap:wrap; margin-bottom:22px; }
.badge { font-size:20px; font-weight:800; padding:10px 18px; border-radius:12px;
         border:1px solid var(--line); background:var(--card); }
h1 { font-size:24px; letter-spacing:-.5px; margin:6px 0 4px; }
.meta { color:var(--muted); font-size:14px; }
.summary { background:var(--card); border:1px solid var(--line);
           border-radius:14px; padding:18px 20px; margin:18px 0;
           font-size:16.5px; }
h2 { font-size:17px; margin:26px 0 10px; color:#f1f5f9; }
.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr));
        gap:14px; }
.stat { background:var(--card); border:1px solid var(--line);
        border-radius:12px; padding:14px 16px; }
.stat .k { color:var(--muted); font-size:12.5px; text-transform:uppercase;
           letter-spacing:.6px; }
.stat .v { font-size:20px; font-weight:700; margin-top:4px; }
.issue { background:var(--card); border:1px solid var(--line);
         border-radius:12px; padding:14px 16px; margin-bottom:10px; }
.issue h4 { font-size:15px; }
.issue .loc { color:#a5b4fc; font-family:ui-monospace,monospace; font-size:13px; }
.issue p { color:var(--muted); font-size:14px; margin-top:6px; }
.pair { background:var(--card); border:1px solid var(--line);
        border-radius:14px; padding:16px; margin-bottom:18px; }
.pair-head { display:flex; justify-content:space-between; align-items:center;
             flex-wrap:wrap; gap:8px; margin-bottom:12px; }
.pair-head .route { font-weight:700; }
.measure { font-family:ui-monospace,monospace; font-size:13px;
           background:#0a0f1f; border:1px solid var(--line);
           padding:5px 10px; border-radius:8px; color:#a5f3fc; }
.shots { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
.shots figure { margin:0; }
.shots img { width:100%; border-radius:10px; border:1px solid var(--line);
             display:block; background:#fff; }
.shots figcaption { text-align:center; font-size:13px; margin-top:7px;
                    color:var(--muted); }
pre { background:#0a0f1f; border:1px solid var(--line); border-radius:12px;
      padding:14px 16px; overflow-x:auto; font-size:13px; color:#a5f3fc;
      font-family:ui-monospace,Menlo,monospace; }
table { width:100%; border-collapse:collapse; font-size:14px;
        background:var(--card); border:1px solid var(--line);
        border-radius:12px; overflow:hidden; }
th,td { padding:9px 12px; text-align:left; border-bottom:1px solid var(--line); }
th { background:#0e1730; color:var(--muted); font-size:12.5px; }
tr:last-child td { border-bottom:none; }
td.num { font-family:ui-monospace,monospace; }
.add { color:#22c55e; } .del { color:#ef4444; }
details { margin-top:10px; } summary { cursor:pointer; color:#93c5fd;
          font-size:14px; }
.footer { margin-top:36px; color:var(--muted); font-size:13px;
          border-top:1px solid var(--line); padding-top:14px; }
@media (max-width:640px){ .shots{grid-template-columns:1fr;} }
"""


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
    icon, color, title = VERDICT_STYLE.get(verdict, VERDICT_STYLE["comment"])

    # ---- stats row ----
    tests = meta.get("tests", {})
    diff = meta.get("diff", {})
    usage = meta.get("usage", {})
    capture = meta.get("capture", {})
    files = diff.get("files", [])

    stats_html = f"""
    <div class="grid">
      <div class="stat"><div class="k">Verdict</div>
        <div class="v" style="color:{color}">{icon} {verdict.replace('_',' ')}</div></div>
      <div class="stat"><div class="k">Tests</div>
        <div class="v" style="color:{'#22c55e' if tests.get('ok') else '#ef4444'}">
          {'PASSED' if tests.get('ok') else 'FAILED'}
          <span style="font-size:13px;color:#94a3b8">({tests.get('duration_s','?')}s)</span>
        </div></div>
      <div class="stat"><div class="k">Changed files</div>
        <div class="v">{len(files)}
          <span class="add">+{diff.get('add',0)}</span>
          <span class="del">-{diff.get('del',0)}</span></div></div>
      <div class="stat"><div class="k">Model cost</div>
        <div class="v" style="font-size:16px">
          ${usage.get('estimated_cost_usd','?')}
          <span style="font-size:12px;color:#94a3b8">
            {usage.get('input_tokens','?')}↓ {usage.get('output_tokens','?')}↑ tok
          </span></div></div>
    </div>"""

    # ---- issues ----
    issues_html = ""
    issues = review.get("issues") or []
    if issues:
        issues_html = "<h2>Issues</h2>"
        for it in issues:
            sev = str(it.get("severity", "low")).lower()
            loc = f'<span class="loc"> {it.get("file","")}</span>' if it.get("file") else ""
            issues_html += f"""
            <div class="issue">
              <h4>{SEV_ICON.get(sev,'⚪')} {it.get('title','issue')}
                  <span style="color:#94a3b8;font-weight:400">· {sev}</span>{loc}</h4>
              {f'<p><b>Evidence:</b> {it.get("evidence","")}</p>' if it.get('evidence') else ''}
              {f'<p><b>Fix:</b> {it.get("suggestion","")}</p>' if it.get('suggestion') else ''}
            </div>"""

    # ---- screenshot pairs ----
    pairs_html = ""
    pairs = capture.get("pairs") or []
    if pairs:
        pairs_html = "<h2>👀 Evidence — BASE → HEAD (measured)</h2>"
        for p in pairs:
            base_rel = p.get("base", "")
            head_rel = p.get("head", "")
            ratio = p.get("ratio")
            measure = p.get("stats_line") or (
                f"measured pixel change {ratio*100:.2f}%" if isinstance(ratio, float) else ""
            )
            pairs_html += f"""
            <div class="pair">
              <div class="pair-head">
                <span class="route">{p.get('route','/')} · {p.get('viewport','')}</span>
                <span class="measure">{measure}</span>
              </div>
              <div class="shots">
                <figure><img src="{base_rel}" alt="BASE"/>
                  <figcaption>BASE (old code)</figcaption></figure>
                <figure><img src="{head_rel}" alt="HEAD"/>
                  <figcaption>HEAD (new code)</figcaption></figure>
              </div>
            </div>"""
    elif capture.get("skipped_reason"):
        pairs_html = (f"<h2>👀 Evidence</h2><p class='meta'>"
                      f"screenshots skipped — {capture['skipped_reason']}</p>")

    # ---- files table ----
    files_html = ""
    if files:
        rows = "".join(
            f"<tr><td>{f.get('path','')}</td>"
            f"<td class='num add'>+{f.get('add',0)}</td>"
            f"<td class='num del'>-{f.get('del',0)}</td></tr>"
            for f in files[:30]
        )
        files_html = f"""
        <h2>Changed files</h2>
        <table><tr><th>path</th><th>+ add</th><th>− del</th></tr>{rows}</table>"""

    # ---- logs ----
    tests_log = (run_dir / "tests.log").read_text(encoding="utf-8")[-4000:] \
        if (run_dir / "tests.log").exists() else "(no test log)"
    diff_txt = (run_dir / "diff.patch").read_text(encoding="utf-8")[-6000:] \
        if (run_dir / "diff.patch").exists() else "(no diff)"

    created = meta.get("created_at") or time.strftime("%Y-%m-%d %H:%M:%S")
    title_txt = meta.get("title", "Proof review")
    labels = " · ".join(x for x in [meta.get("base_label"), meta.get("head_label")] if x)

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Proof · {title_txt}</title><style>{CSS}</style></head>
<body><div class="wrap">
  <div class="top">
    <div class="badge" style="color:{color}">{icon} Proof</div>
    <div class="meta">{created}{' · ' + labels if labels else ''}</div>
  </div>
  <h1>{title_txt}</h1>
  <p class="meta">{meta.get('run_id','')} · {' · '.join(
      f"{c.get('route','/')}·{c.get('viewport','')}" for c in pairs
  ) if pairs else ''}</p>

  <div class="summary">{review.get('summary','(no summary)')}</div>
  {stats_html}
  {issues_html}
  {pairs_html}
  {files_html}

  <h2>🧪 Test run</h2>
  <details {'open' if not tests.get('ok') else ''}>
    <summary>{'show' if tests.get('ok') else 'FAILED — show'} output</summary>
    <pre>{tests_log}</pre></details>

  <h2> unified diff </h2>
  <details><summary>show diff</summary><pre>{diff_txt}</pre></details>

  <div class="footer">
    Proof · Nebius Token Factory · <code>nvidia/Nemotron-3.5-Super-VL</code>
    {f"· {usage.get('model','')}" if usage else ''}
    {f"· {usage.get('calls',0)} call(s)" if usage else ''}
  </div>
</div></body></html>"""

    out = run_dir / "index.html"
    out.write_text(html, encoding="utf-8")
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
