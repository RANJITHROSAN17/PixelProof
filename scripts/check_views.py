"""Click-through test for EVERY option in the PixelProof workspace (mocked GitHub API).

Covers: sidebar nav views, breadcrumbs, workspace switcher, mode chip, honest
post/rerun, connect, repositories+metrics live data, tabs, evidence controls,
command palette, decisions, and the mobile drawer.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PORT = 8899
REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_REVIEW = (REPO_ROOT / "tests" / "fixtures" / "real_review.md").read_text()
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("PASS  " if cond else "FAIL  ") + name + (f"  [{detail}]" if detail and not cond else ""), flush=True)


def run():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "-d", str(REPO_ROOT / "landing")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.0)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1440, "height": 950})
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def handle(route, request):
                url, method = request.url, request.method
                path = url.split("api.github.com", 1)[-1]

                def ok(payload, status=200):
                    route.fulfill(status=status, content_type="application/json",
                                  headers={"Access-Control-Allow-Origin": "*"},
                                  body="" if payload is None else json.dumps(payload))

                def pr(number, title, state="open", head="feat/x", merged=False, updated="2026-12-21T06:00:00Z"):
                    return {"number": number, "title": title, "state": state,
                            "user": {"login": "tester"}, "head": {"ref": head}, "base": {"ref": "main"},
                            "html_url": f"https://github.com/RANJITHROSAN17/pixelproof-demo-app/pull/{number}",
                            "updated_at": updated, "merged_at": "2026-12-21T07:00:00Z" if merged else None}

                now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                earlier = "2026-12-20T18:00:00Z"

                if method == "GET" and path.startswith("/users/"):
                    ok([{"full_name": "RANJITHROSAN17/pixelproof-demo-app", "name": "pixelproof-demo-app",
                         "description": "Live demo target", "language": "HTML", "stargazers_count": 3,
                         "updated_at": earlier, "private": False},
                        {"full_name": "RANJITHROSAN17/PixelProof", "name": "PixelProof",
                         "description": "Evidence-grounded PR review pipeline", "language": "Python",
                         "stargazers_count": 12, "updated_at": earlier, "private": False},
                        {"full_name": "RANJITHROSAN17/yolov3", "name": "yolov3",
                         "description": "YOLOv3 training", "language": "Python", "stargazers_count": 4,
                         "updated_at": earlier, "private": False},
                        {"full_name": "RANJITHROSAN17/Wrytrove", "name": "Wrytrove",
                         "description": "Weekend project", "language": None, "stargazers_count": 0,
                         "updated_at": earlier, "private": False}])
                elif method == "GET" and path.startswith("/user/repos"):
                    ok([{"full_name": "tester/alpha", "description": "First real repo", "language": "Python",
                         "stargazers_count": 5, "updated_at": "2026-12-19T10:00:00Z", "private": False},
                        {"full_name": "tester/beta", "description": "Second real repo", "language": "Go",
                         "stargazers_count": 2, "updated_at": "2026-12-18T10:00:00Z", "private": True},
                        {"full_name": "tester/gamma", "description": "Third", "language": None,
                         "stargazers_count": 0, "updated_at": "2026-12-10T10:00:00Z", "private": False}])
                elif method == "GET" and path.startswith("/user"):
                    ok({"login": "tester", "name": "Test User"})
                elif method == "GET" and path == "/repos/RANJITHROSAN17/pixelproof-demo-app":
                    ok({"full_name": "RANJITHROSAN17/pixelproof-demo-app", "default_branch": "main",
                        "description": "Companion demo app", "stargazers_count": 0,
                        "html_url": "https://github.com/RANJITHROSAN17/pixelproof-demo-app",
                        "updated_at": earlier, "private": False})
                elif method == "GET" and "/actions/runs/" in path and path.endswith("/jobs"):
                    ok({"jobs": [{"name": "review", "status": "completed", "conclusion": "success",
                                  "started_at": earlier, "completed_at": "2026-12-20T18:01:00Z",
                                  "steps": [
                                      {"name": "Set up job", "conclusion": "success", "number": 1,
                                       "started_at": earlier, "completed_at": "2026-12-20T18:00:10Z"},
                                      {"name": "Run PixelProof review", "conclusion": "success", "number": 2,
                                       "started_at": "2026-12-20T18:00:10Z", "completed_at": "2026-12-20T18:01:00Z"}]}]})
                elif method == "GET" and "/actions/runs?" in path:
                    ok({"total_count": 3, "workflow_runs": [
                        {"id": 1, "run_number": 6, "event": "workflow_dispatch", "status": "completed",
                         "conclusion": "success", "created_at": earlier, "updated_at": "2026-12-20T18:01:00Z",
                         "html_url": "https://github.com/RANJITHROSAN17/pixelproof-demo-app/actions/runs/1"},
                        {"id": 2, "run_number": 5, "event": "workflow_dispatch", "status": "completed",
                         "conclusion": "success", "created_at": earlier, "updated_at": "2026-12-20T18:01:10Z",
                         "html_url": "https://github.com/RANJITHROSAN17/pixelproof-demo-app/actions/runs/2"},
                        {"id": 3, "run_number": 4, "event": "pull_request", "status": "completed",
                         "conclusion": "failure", "created_at": earlier, "updated_at": "2026-12-20T18:01:30Z",
                         "html_url": "https://github.com/RANJITHROSAN17/pixelproof-demo-app/actions/runs/3"}]})
                elif method == "GET" and "/pulls?" in path and "state=open" in path:
                    ok([pr(7, "Add dark mode"), pr(9, "Fix header wrap", head="fix/header")])
                elif method == "GET" and "/pulls?" in path and "state=all" in path:
                    ok([pr(3, "Add dark mode", merged=True, head="feat/dark", updated="2026-12-21T07:00:00Z"),
                        pr(7, "Add dark mode"), pr(9, "Fix header wrap", head="fix/header")])
                elif method == "GET" and "/pulls/3/reviews" in path:
                    ok([{"body": REAL_REVIEW, "submitted_at": now, "html_url": "https://x/r#3",
                         "user": {"login": "github-actions[bot]"}, "state": "CHANGES_REQUESTED"}])
                elif method == "GET" and "/pulls/" in path and path.endswith("/reviews"):
                    ok([])
                elif method == "GET" and "/pulls/" in path and "/files" in path:
                    ok([{"filename": "styles.css", "additions": 3, "deletions": 0, "changes": 3,
                         "status": "modified", "patch": "@@ -1,0 +1,3 @@\n+.dark { color: #000; }"},
                        {"filename": "index.html", "additions": 1, "deletions": 1, "changes": 1,
                         "status": "modified", "patch": "@@ -2,1 +2,1 @@\n-<title>A</title>\n+<title>B</title>"}])
                elif method == "GET" and "/pulls/" in path:
                    ok(pr(2, "Fix mobile navigation", state="open", head="fix/mobile-nav"))
                elif method == "GET" and "/actions/secrets" in path:
                    ok({"secrets": [{"name": "NEBIUS_API_KEY"}, {"name": "TAVILY_API_KEY"}]})
                elif method == "GET" and "/actions/workflows" in path:
                    ok({"workflows": [{"id": 77, "name": "PixelProof review",
                                       "path": ".github/workflows/pixelproof.yml", "state": "active"}]})
                elif method == "GET" and "/contents/" in path:
                    route.fulfill(status=404, content_type="application/json",
                                  headers={"Access-Control-Allow-Origin": "*"}, body="{\"message\":\"Not Found\"}")
                elif method == "POST" and "/dispatches" in path:
                    ok(None, 204)
                else:
                    ok({})

            ctx.route("https://api.github.com/**", handle)
            page.goto(f"http://localhost:{PORT}/index.html", wait_until="networkidle")
            try:
                page.wait_for_function(
                    "document.getElementById('prTitle') && !document.getElementById('prTitle').textContent.includes('Loading')",
                    timeout=10000)
            except Exception:
                pass
            page.wait_for_timeout(300)

            # ---------- disconnected pass ----------
            for section, view in [("Overview", "view-overview"), ("Repositories", "view-repositories"),
                                  ("Metrics", "view-metrics"), ("Guardrails", "view-guardrails"),
                                  ("Integrations", "view-integrations")]:
                page.click(f'.nav-item[data-nav="{section}"]')
                page.wait_for_timeout(350)
                visible = page.evaluate(f"!document.getElementById('{view}').hidden")
                active = page.evaluate(f"document.querySelector('.nav-item.active')?.dataset.nav === '{section}'")
                check(f"nav {section} opens view + stays active", visible and active)
            check("guardrails has 6 cards", page.locator(".guard-card").count() == 6)
            check("integrations shows 4 services", page.locator(".integ-card").count() == 4)
            check("github card public reads", "public reads only" in page.inner_text("#integGrid").lower())

            page.click('.nav-item[data-nav="Repositories"]')
            page.wait_for_timeout(300)
            try:
                page.wait_for_function("document.querySelectorAll('#repoList .repo-row').length >= 4", timeout=8000)
            except Exception:
                pass
            check("repos PUBLIC tag", page.inner_text("#repoTag").strip() == "PUBLIC", page.inner_text("#repoTag"))
            n = page.locator("#repoList .repo-row").count()
            check("repos public rows (≥4)", n >= 4, str(n))
            page.fill("#repoFilter", "demo")
            page.wait_for_timeout(200)
            visible_rows = page.evaluate("[...document.querySelectorAll('#repoList .repo-row')].filter(r => r.style.display !== 'none').length")
            check("repo filter narrows to 1", visible_rows == 1, str(visible_rows))
            page.fill("#repoFilter", "")

            page.click('.nav-item[data-nav="Metrics"]')
            try:
                page.wait_for_function(
                    "/pipeline runs/i.test(document.getElementById('metricsGrid').innerText)", timeout=8000)
            except Exception:
                pass
            check("metrics real tiles", "3" in page.inner_text("#metricsGrid"), page.inner_text("#metricsGrid")[:60].replace("\n", " "))
            check("metrics bars", page.locator("#metricsBars .mbar").count() >= 3)

            # breadcrumbs
            page.click('.breadcrumbs a[href="#repositories"]')
            page.wait_for_timeout(300)
            check("breadcrumb → Repositories view", page.evaluate("!document.getElementById('view-repositories').hidden"))
            page.click("#crumbRepo")
            page.wait_for_timeout(300)
            check("breadcrumb repo → Reviews workspace", page.evaluate("!document.getElementById('reviews').hidden && document.getElementById('view-repositories').hidden"))

            # workspace switcher
            page.click("#wsBtn")
            page.wait_for_timeout(200)
            check("switcher popover opens", page.is_visible("#wsPopover"))
            page.click('[data-ws="mine"]')
            page.wait_for_timeout(300)
            check("switcher mine (disconnected) → connect modal", page.is_visible("#connectModal"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)

            # mode chip + honest post + honest rerun
            page.click("#modeChip")
            page.wait_for_timeout(250)
            check("mode chip real-source toast", any("Real data" in t for t in page.eval_on_selector_all(".toast", "els => els.map(e => e.innerText)")))
            page.click("#postReview")
            page.wait_for_timeout(400)
            toasts = page.eval_on_selector_all(".toast", "els => els.map(e => e.innerText)")
            check("post decision → connect gate (no fake success)",
                  page.is_visible("#connectModal") and "Review posted" not in " ".join(toasts))
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)
            page.click("#rerunBtn")
            page.wait_for_timeout(350)
            check("rerun routes to real path (connect modal, no token)", page.is_visible("#connectModal"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)

            # ---------- connect ----------
            page.click("#connectBtn")
            page.fill("#patInput", "ghp_faketoken123")
            page.click("#patConnectBtn")
            page.wait_for_function("document.getElementById('connectBtn').textContent.includes('@tester')", timeout=5000)
            check("connected as @tester", True)
            # pending start (from the earlier disconnected rerun) now opens the run modal
            page.wait_for_timeout(400)
            check("pending start opens run modal after connect",
                  page.is_visible("#newReviewModal") and page.is_visible("#runProgress"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(250)

            # ---------- connected pass ----------
            page.click('.nav-item[data-nav="Repositories"]')
            page.wait_for_timeout(500)
            check("repos LIVE tag", page.inner_text("#repoTag") == "LIVE")
            check("real repo rows (3)", page.locator("#repoList .repo-row").count() == 3)
            check("private badge on beta", "private" in page.inner_text("#repoList").lower())
            page.click('#repoList [data-prs="0"]')
            page.wait_for_timeout(500)
            check("PR picker opens", page.locator(".pr-pick button").count() == 2)
            page.click(".pr-pick button >> nth=0")
            page.wait_for_timeout(400)
            check("PR pick opens review modal prefilled",
                  page.is_visible("#newReviewModal")
                  and "/pull/7" in page.input_value("#prUrl"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(250)

            page.click('.nav-item[data-nav="Metrics"]')
            page.wait_for_timeout(600)
            mt = page.inner_text("#metricsGrid")
            check("metrics tiles (3 runs, GITHUB source)", "3" in mt and "GITHUB" in mt, mt[:80].replace("\n", " "))
            check("success rate 67%", "67%" in mt)
            check("last-runs bars", page.locator("#metricsBars .mbar").count() == 3)

            page.click('.nav-item[data-nav="Integrations"]')
            page.wait_for_timeout(300)
            it = page.inner_text("#integGrid")
            check("github card connected @tester", "connected @tester" in it.lower())
            check("nebius + tavily configured", it.lower().count("configured") >= 2 or "wired in proof.yml" in it.lower(), it[:120].replace("\n", " "))

            # switcher live → repositories
            page.click("#wsBtn")
            page.wait_for_timeout(150)
            page.click('[data-ws="mine"]')
            page.wait_for_timeout(350)
            check("switcher mine → Repositories view", page.evaluate("!document.getElementById('view-repositories').hidden"))

            # ---------- workspace controls (back on Reviews) ----------
            page.click('.nav-item[data-nav="Reviews"]')
            page.wait_for_timeout(250)
            for tab in ["review", "changes", "tests", "evidence"]:
                page.click(f'[data-tab="{tab}"]')
                page.wait_for_timeout(220)
                sel = page.get_attribute(f'[data-tab="{tab}"]', "aria-selected")
                check(f"tab {tab} activates", sel == "true")
            # evidence controls (visible on evidence tab? controls sit on review tab's visual card)
            page.click('[data-tab="review"]')
            page.wait_for_timeout(250)
            nvp = page.locator("[data-viewport-idx]").count()
            check("viewport pair buttons present", nvp >= 1, str(nvp))
            if nvp > 1:
                page.click("[data-viewport-idx='1']")
                page.wait_for_timeout(250)
            page.click('[data-view="overlay"]')
            page.wait_for_timeout(200)
            check("view mode toggle", "active" in (page.get_attribute('[data-view="overlay"]', "class") or ""))
            page.click('[data-view="split"]')
            if nvp > 1:
                page.click("[data-viewport-idx='0']")
                page.wait_for_timeout(200)
            page.click("#expandEvidence")
            page.wait_for_timeout(250)
            check("lightbox opens", page.is_visible("#evidenceLightbox"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(200)
            check("lightbox closes", not page.is_visible("#evidenceLightbox"))
            page.click('[data-tab="changes"]')
            page.wait_for_timeout(250)
            page.click("#copyPatch")
            page.wait_for_timeout(250)
            check("copy patch toast", any("copied" in t.lower() for t in page.eval_on_selector_all(".toast", "els => els.map(e => e.innerText)")))
            page.click('[data-tab="review"]')
            page.wait_for_timeout(250)
            page.click('[data-decision="approve"]')
            page.wait_for_timeout(200)
            check("decision approve selected", "selected" in (page.get_attribute('[data-decision="approve"]', "class") or ""))
            page.click("#shareBtn")
            page.wait_for_timeout(250)
            check("share toast", any("copied" in t.lower() for t in page.eval_on_selector_all(".toast", "els => els.map(e => e.innerText)")))

            # ---------- command palette ----------
            page.keyboard.press("Control+k")
            page.wait_for_timeout(300)
            check("command palette opens", page.is_visible("#commandModal"))
            check("cmd current shows real PR", "PR #" in page.inner_text("#cmdRecent"), page.inner_text("#cmdRecent")[:60])
            page.click('[data-command="current"]')
            page.wait_for_timeout(300)
            check("cmd current → reviews view", page.evaluate("!document.getElementById('reviews').hidden"))
            page.keyboard.press("Control+k")
            page.wait_for_timeout(250)
            page.click('[data-command="evidence"]')
            page.wait_for_timeout(500)
            check("cmd evidence → review tab", page.get_attribute('[data-tab="review"]', "aria-selected") == "true"
                  and page.evaluate("!document.getElementById('reviews').hidden"))
            page.keyboard.press("Control+k")
            page.wait_for_timeout(250)
            page.click('[data-command="rerun"]')
            page.wait_for_timeout(500)
            check("cmd rerun → live run phase (real dispatch path)",
                  page.is_visible("#newReviewModal") and page.is_visible("#runProgress"))
            page.keyboard.press("Escape")
            page.wait_for_timeout(250)

            # ---------- mobile drawer ----------
            m = ctx.new_page()
            m.set_viewport_size({"width": 390, "height": 844})
            m.goto(f"http://localhost:{PORT}/index.html", wait_until="networkidle")
            m.wait_for_timeout(400)
            m.click("#menuBtn")
            m.wait_for_timeout(300)
            check("mobile menu opens sidebar", "open" in (m.get_attribute("#sidebar", "class") or ""))
            m.click('.nav-item[data-nav="Metrics"]')
            m.wait_for_timeout(400)
            check("mobile nav switches view", m.evaluate("!document.getElementById('view-metrics').hidden"))
            check("mobile nav closes drawer", "open" not in (m.get_attribute("#sidebar", "class") or ""))
            m.close()

            check("no page JS errors", not errors, "; ".join(errors[:3]))
            browser.close()
    finally:
        server.terminate()

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run())
