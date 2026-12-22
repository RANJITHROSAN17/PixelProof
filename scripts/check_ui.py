"""Playwright test for PixelProof Live Mode UI (mocked GitHub API).

Covers: connect flow, dispatch+poll orchestration, real-review parsing/render,
decision posting, and the not-connected guard. Uses the genuine review body
captured from run 50664957566 as the fixture.
"""
import base64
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
    results.append((name, bool(cond), detail))
    print(("PASS  " if cond else "FAIL  ") + name + (f"  [{detail}]" if detail and not cond else ""))


def run():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "-d", str(REPO_ROOT / "landing")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.0)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1440, "height": 900})
            try:
                ctx.grant_permissions(["clipboard-read", "clipboard-write"])
            except Exception:
                pass
            page = ctx.new_page()

            state = {"polls": 0, "posted": [], "dispatched": 0, "token_seen": None,
                     "fail_mode": False, "installed": None, "installed_b64": None,
                     "installed_branch": None, "branch_created": None,
                     "pr_created": None, "pr_count": 0}

            def handle(route, request):
                url = request.url
                method = request.method
                path = url.split("api.github.com", 1)[-1]
                if request.headers.get("authorization"):
                    state["token_seen"] = request.headers["authorization"]

                def ok(payload, status=200):
                    route.fulfill(
                        status=status,
                        content_type="application/json",
                        headers={"Access-Control-Allow-Origin": "*"},
                        body="" if payload is None else json.dumps(payload),
                    )

                if method == "GET" and path == "/user":
                    route.fulfill(
                        status=200, content_type="application/json",
                        headers={"Access-Control-Allow-Origin": "*",
                                 "Access-Control-Expose-Headers": "x-oauth-scopes",
                                 "x-oauth-scopes": "repo"},
                        body=json.dumps({"login": "tester", "name": "Test User"}))
                elif method == "GET" and path.startswith("/user/repos"):
                    ok([
                        {"full_name": "tester/demo", "name": "demo",
                         "description": "Test repo with a fairly long description for laptop layout checks",
                         "language": "Python", "stargazers_count": 7,
                         "updated_at": "2026-12-21T06:00:00Z", "private": False},
                        {"full_name": "tester/another-repository-with-a-long-name-for-overflow",
                         "name": "another", "description": "Second", "language": None,
                         "stargazers_count": 1, "updated_at": "2026-12-20T06:00:00Z", "private": True},
                        {"full_name": "tester/third", "name": "third", "description": "Third",
                         "language": "JS", "stargazers_count": 0,
                         "updated_at": "2026-12-19T06:00:00Z", "private": False},
                    ])
                elif "/tester/no-workflow/" in path and method == "GET" and path.endswith("/actions/workflows"):
                    ok({"total_count": 0, "workflows": []})
                elif "/tester/no-workflow/" in path and method == "GET" and path.endswith("/actions/secrets"):
                    ok({"secrets": [{"name": "TAVILY_API_KEY"}]})
                elif "/tester/no-workflow/" in path and method == "PUT" and "/contents/" in path:
                    state["installed"] = path
                    try:
                        state["installed_b64"] = json.loads(request.post_data or "{}").get("content")
                    except Exception:
                        state["installed_b64"] = None
                    ok({"content": {"sha": "abc123"}}, 201)
                elif method == "GET" and path == "/repos/tester/no-workflow":
                    ok({"default_branch": "main"})
                elif method == "GET" and path == "/repos/tester/demo":
                    ok({"default_branch": "main"})
                elif method == "GET" and path.startswith("/repos/tester/demo/pulls?"):
                    ok([{"number": 7, "title": "Add healthcheck endpoint",
                         "html_url": "https://github.com/tester/demo/pull/7",
                         "user": {"login": "tester"}, "draft": False}])
                elif method == "GET" and path == "/repos/tester/rules-repo":
                    ok({"default_branch": "main"})
                elif "/tester/rules-repo/" in path and method == "GET" and path.endswith("/actions/workflows"):
                    ok({"total_count": 0, "workflows": []})
                elif "/tester/rules-repo/" in path and method == "GET" and path.endswith("/actions/secrets"):
                    ok({"secrets": []})
                elif "/tester/rules-repo/" in path and method == "PUT" and "/contents/" in path:
                    body = json.loads(request.post_data or "{}")
                    if body.get("branch") == "main":
                        ok({"message": "Repository rule violations found Changes must be made "
                                      "through a pull request. 4 of 4 required status checks are expected.",
                            "documentation_url": "https://docs.github.com/rest"}, 409)
                    else:
                        state["installed"] = path
                        state["installed_b64"] = body.get("content")
                        state["installed_branch"] = body.get("branch")
                        ok({"content": {"sha": "abc123"}}, 201)
                elif "/tester/rules-repo/" in path and method == "GET" and "/git/ref/" in path:
                    ok({"ref": "refs/heads/main", "object": {"type": "commit", "sha": "baseSHA1234"}})
                elif "/tester/rules-repo/" in path and method == "POST" and path.endswith("/git/refs"):
                    state["branch_created"] = json.loads(request.post_data or "{}").get("ref")
                    ok({"ref": state["branch_created"], "object": {"sha": "baseSHA1234"}}, 201)
                elif "/tester/rules-repo/" in path and method == "POST" and path.endswith("/pulls"):
                    state["pr_created"] = json.loads(request.post_data or "{}")
                    state["pr_count"] += 1
                    ok({"number": 12, "html_url": "https://github.com/tester/rules-repo/pull/12",
                        "head": {"ref": state.get("installed_branch") or "pixelproof-install"},
                        "base": {"ref": "main"}}, 201)
                elif "/tester/rules-repo/" in path and method == "GET" and "/pulls?" in path:
                    ok([{"number": 12,
                         "html_url": "https://github.com/tester/rules-repo/pull/12",
                         "head": {"ref": state.get("installed_branch") or "pixelproof-install"}}]
                       if state.get("pr_created") else [])
                elif method == "GET" and "/actions/workflows?" in path or (method == "GET" and path.endswith("/actions/workflows")):
                    ok({"total_count": 1, "workflows": [{
                        "id": 77, "name": "PixelProof review",
                        "path": ".github/workflows/pixelproof.yml", "state": "active"}]})
                elif method == "POST" and "/dispatches" in path:
                    state["dispatched"] += 1
                    ok(None, 204)
                elif method == "GET" and "/actions/runs?" in path:
                    state["polls"] += 1
                    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    if state.get("pollFailOnce"):
                        state["pollFailOnce"] -= 1
                        ok({"message": "server error"}, 500)
                        return
                    if state["fail_mode"]:
                        run_obj = {"id": 555, "name": "PixelProof review", "event": "workflow_dispatch",
                                   "status": "completed", "conclusion": "failure",
                                   "path": ".github/workflows/pixelproof.yml",
                                   "created_at": now, "html_url": "https://github.com/tester/demo/actions/runs/555",
                                   "run_number": 7}
                    elif state["polls"] == 1:
                        run_obj = {"id": 555, "name": "PixelProof review", "event": "workflow_dispatch",
                                   "status": "queued", "conclusion": None, "path": ".github/workflows/pixelproof.yml",
                                   "created_at": now, "html_url": "https://github.com/tester/demo/actions/runs/555",
                                   "run_number": 7}
                    else:
                        run_obj = {"id": 555, "name": "PixelProof review", "event": "workflow_dispatch",
                                   "status": "completed", "conclusion": "success",
                                   "path": ".github/workflows/pixelproof.yml",
                                   "created_at": now, "html_url": "https://github.com/tester/demo/actions/runs/555",
                                   "run_number": 7}
                    ok({"workflow_runs": [run_obj]})
                elif method == "GET" and "/jobs" in path:
                    if state["fail_mode"]:
                        ok({"jobs": [{"steps": [
                            {"name": "Set up job", "status": "completed", "conclusion": "success"},
                            {"name": "Run PixelProof review", "status": "completed", "conclusion": "failure"},
                        ]}]})
                    else:
                        ok({"jobs": [{"steps": [
                            {"name": "Set up job", "status": "completed", "conclusion": "success"},
                            {"name": "Install PixelProof from source", "status": "completed", "conclusion": "success"},
                            {"name": "Run PixelProof review", "status": "completed", "conclusion": "success"},
                        ]}]})
                elif method == "GET" and "/issues/2/comments" in path:
                    ok([])
                elif method == "GET" and "/pulls/2/reviews" in path:
                    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    ok([{"body": REAL_REVIEW, "submitted_at": now,
                         "html_url": "https://github.com/tester/demo/pull/2#pullrequestreview-1",
                         "user": {"login": "github-actions[bot]"}, "state": "CHANGES_REQUESTED"}])
                elif method == "POST" and "/pulls/2/reviews" in path:
                    state["posted"].append(json.loads(request.post_data or "{}"))
                    ok({"id": 9})
                elif method == "GET" and path.endswith("/pulls/2") and "/reviews" not in path:
                    ok({"head": {"sha": "cafe1234"}})
                elif method == "GET" and "/commits/cafe1234/statuses" in path:
                    mode = state.get("status_mode", "success")
                    if mode == "none":
                        ok({"statuses": []})
                    else:
                        ok({"statuses": [{
                            "context": "proof/visual-review",
                            "state": "failure" if mode == "fail" else "success",
                            "description": "Proof changes requested · 3 issues (1 visual) · ~$0.0020",
                            "target_url": "https://github.com/tester/demo/pull/2#pullrequestreview-1",
                        }]})
                elif method == "GET" and "/actions/workflows/pixelproof.yml/runs" in path:
                    if state.get("runs_fail"):
                        ok({"message": "server error"}, 500)
                    else:
                        runs = []
                        for n in range(3):
                            runs.append({
                                "id": 900 + n, "run_number": 20 + n,
                                "event": "pull_request", "status": "completed",
                                "conclusion": "success" if n < 2 else "failure",
                                "created_at": "2026-12-21T10:00:00Z",
                                "updated_at": "2026-12-21T10:01:00Z",
                                "html_url": "https://github.com/tester/demo/actions/runs/900",
                            })
                        ok({"total_count": 22, "workflow_runs": runs})
                else:
                    ok({})

            ctx.route("https://api.github.com/**", handle)
            ctx.route(
                "https://raw.githubusercontent.com/**",
                lambda route: route.fulfill(
                    status=200, content_type="text/plain",
                    body="# PixelProof — runs on any repo\n"
                         "# skip note: ⏭️ secrets unavailable · green on purpose\n"
                         "name: PixelProof review\non: workflow_dispatch\n",
                ),
            )

            # ---- Test A: connect flow ----
            page.goto(f"http://localhost:{PORT}/index.html", wait_until="networkidle")
            page.wait_for_timeout(300)
            check("A1 topbar shows Connect GitHub", "connect github" in page.inner_text("#connectBtn").lower())
            page.click("#connectBtn")
            page.wait_for_selector("#connectModal", state="visible")
            check("A2 connect modal opens", page.is_visible("#connectModal"))
            check("A3 privacy note present", "only in this browser" in page.inner_text("#connectModal"))
            page.fill("#patInput", "ghp_faketoken123")
            page.click("#patConnectBtn")
            page.wait_for_function("document.getElementById('connectBtn').textContent.includes('@tester')", timeout=5000)
            check("A4 connected as @tester", "@tester" in page.inner_text("#connectBtn").lower())
            check("A5 token sent only to api.github.com",
                  state["token_seen"] == "Bearer ghp_faketoken123", str(state["token_seen"]))
            page.click("#connectBtn")
            page.wait_for_selector("#connectModal", state="visible")
            acct = page.inner_text("#connectAccount")
            check("A6 token scopes displayed", "token scopes" in acct and "repo" in acct, acct[:100])
            page.keyboard.press("Escape")
            page.wait_for_selector("#connectModal", state="hidden")

            # ---- Test B: live run orchestration ----
            page.click("#newReviewBtn")
            page.wait_for_selector("#newReviewModal", state="visible")
            page.fill("#prUrl", "https://github.com/tester/demo/pull/2")
            page.click("#reviewForm button[type=submit]")
            page.wait_for_selector("#runProgress", state="visible", timeout=5000)
            check("B1 run phase shown", page.is_visible("#runProgress"))
            page.wait_for_selector("#liveResult", state="visible", timeout=30000)
            check("B2 results rendered after polls", page.is_visible("#liveResult"))
            check("B3 workflow dispatched exactly once", state["dispatched"] == 1, str(state["dispatched"]))
            verdict = page.inner_text(".live-verdict strong")
            check("B4 verdict parsed", "Proof requests changes" in verdict, verdict)
            check("B5 verdict chip is red (fail)", "fail" in (page.get_attribute(".live-verdict", "class") or ""))
            n_issues = page.locator(".live-issues li").count()
            check("B6 four issues parsed", n_issues == 4, str(n_issues))
            n_figs = page.locator(".live-imgs figure").count()
            check("B7 two evidence figures", n_figs == 2, str(n_figs))
            cost = page.inner_text(".live-cost")
            check("B8 cost rendered", "$0.0090" in cost and "23291" in cost, cost[:80])
            check("B9 tests section", "false security" in page.inner_text(".live-tests"))
            img_srcs = page.eval_on_selector_all(".live-imgs img", "els => els.map(e => e.src)")
            check("B10 images point at raw.githubusercontent", all("raw.githubusercontent.com" in s for s in img_srcs) and len(img_srcs) == 4, str(img_srcs))
            summary = page.inner_text(".live-summary")
            check("B11 summary paragraph", "mobile navigation" in summary, summary[:60])
            check("B12 run link present", "actions/runs/555" in page.inner_html("#liveResult"))

            # ---- Test C: real decision posting ----
            page.fill("#liveNote", "Confirmed on the evidence — splitting the rebrand out.")
            page.click("#livePostBtn")
            page.wait_for_function("document.getElementById('livePostBtn').textContent.includes('Posted')", timeout=5000)
            check("C1 post button confirms", "Posted" in page.inner_text("#livePostBtn"))
            check("C2 POST review payload real", len(state["posted"]) == 1
                  and state["posted"][0].get("event") == "APPROVE"
                  and "splitting the rebrand" in state["posted"][0].get("body", ""),
                  json.dumps(state["posted"]))

            # ---- Test M: exports, session cost, verdict history ----
            session_txt = page.inner_text("#sessionCost")
            check("M1 session spend tracked", "SESSION" in session_txt and "$" in session_txt, session_txt)
            page.click("#liveCopyMd")
            page.wait_for_timeout(400)
            clip = page.evaluate("navigator.clipboard.readText().catch(() => '')")
            check("M2 copy Markdown works", "###" in (clip or ""), (clip or "")[:60])
            with page.expect_download() as dl_info:
                page.click("#liveDlJson")
            dl = dl_info.value
            check("M3 evidence JSON downloads",
                  dl.suggested_filename == "pixelproof-tester-demo-pr2.json", dl.suggested_filename)
            decisions = page.evaluate("JSON.parse(localStorage.getItem('pixelproof.decisions.v1') || '[]')")
            check("M4 decision recorded", len(decisions) == 1
                  and decisions[0].get("event") == "APPROVE"
                  and "pull/2" in (decisions[0].get("url") or ""), json.dumps(decisions)[:160])
            page.click("#newReviewModal .modal-close")
            page.wait_for_selector("#newReviewModal", state="hidden")
            page.click('[data-tab="evidence"]')
            page.wait_for_timeout(300)
            vh = page.inner_text("#verdictHistory")
            check("M5 verdict history renders", "approve" in vh.lower() and "tester/demo" in vh, vh[:120])
            page.click('[data-tab="review"]')
            page.wait_for_timeout(200)

            # ---- Test D: not-connected guard ----
            page2 = ctx.new_page()
            page2.goto(f"http://localhost:{PORT}/index.html", wait_until="networkidle")
            page2.evaluate("localStorage.removeItem('pixelproof.gh.token')")
            page2.reload(wait_until="networkidle")
            page2.click("#newReviewBtn")
            page2.fill("#prUrl", "https://github.com/tester/demo/pull/2")
            page2.click("#reviewForm button[type=submit]")
            page2.wait_for_selector("#connectModal", state="visible", timeout=5000)
            check("D1 submit without token opens connect", page2.is_visible("#connectModal"))
            page2.close()
            # localStorage is shared across pages in this context — restore page1's token
            page.evaluate("localStorage.setItem('pixelproof.gh.token', 'ghp_faketoken123')")

            def reopen():
                """Close the modal if a previous test left it open, then reopen fresh."""
                if page.is_visible("#newReviewModal"):
                    page.click("#newReviewModal .modal-close")
                    page.wait_for_selector("#newReviewModal", state="hidden", timeout=3000)
                page.click("#newReviewBtn")
                page.wait_for_selector("#newReviewModal", state="visible")

            # ---- Test E: repo without the workflow → setup wizard ----
            reopen()
            page.fill("#prUrl", "https://github.com/tester/no-workflow/pull/3")
            page.click("#reviewForm button[type=submit]")
            page.wait_for_selector("#setupWizard", state="visible", timeout=5000)
            check("E1 setup wizard appears", page.is_visible("#setupWizard"))
            check("E2 install button present", page.is_visible("#wfInstallBtn"))
            secrets_txt = page.inner_text("#setupSecrets")
            check("E3 required NEBIUS listed missing",
                  "NEBIUS_API_KEY" in secrets_txt and "required" in secrets_txt and "\u2717" in secrets_txt,
                  secrets_txt[:140])
            check("E4 optional TAVILY listed set",
                  "TAVILY_API_KEY" in secrets_txt and "\u2713" in secrets_txt, secrets_txt[:140])
            check("E5 re-check button present", page.is_visible("#setupRecheckBtn"))
            check("E6 no dispatch for un-setup repo", state["dispatched"] == 1, str(state["dispatched"]))
            page.click("#wfInstallBtn")
            page.wait_for_function(
                "document.getElementById('wfStatus').textContent.includes('\\u2713')", timeout=5000)
            check("E7 workflow file installed via contents API",
                  state["installed"] is not None and "pixelproof.yml" in state["installed"],
                  str(state["installed"]))
            decoded = base64.b64decode(state["installed_b64"] or "").decode("utf-8", "replace")
            check("E7b install body keeps non-ASCII (UTF-8 round-trip)",
                  "\u2014" in decoded and "\u23ed" in decoded, decoded[:80])
            check("E8 install status green", "\u2713" in page.inner_text("#wfStatus"),
                  page.inner_text("#wfStatus"))

            # ---- Test E (rules repo): direct push forbidden → branch + PR fallback ----
            reopen()
            page.fill("#prUrl", "https://github.com/tester/rules-repo/pull/5")
            page.click("#reviewForm button[type=submit]")
            page.wait_for_selector("#setupWizard", state="visible", timeout=5000)
            page.click("#wfInstallBtn")
            page.wait_for_function(
                "document.getElementById('wfStatus').textContent.includes('\\u2713')", timeout=6000)
            check("E9 409 rules → install branch created from main",
                  str(state.get("branch_created") or "").startswith("refs/heads/pixelproof-install"),
                  str(state.get("branch_created")))
            pr = state.get("pr_created")
            check("E10 workflow committed on branch + PR targets main",
                  str(state.get("installed_branch") or "").startswith("pixelproof-install")
                  and isinstance(pr, dict) and pr.get("base") == "main",
                  f"branch={state.get('installed_branch')} pr={pr}")
            st = page.inner_text("#wfStatus")
            check("E11 wizard status shows PR opened", "PR" in st and "12" in st, st)
            href = page.get_attribute("#wfPrLink", "href") if page.is_visible("#wfPrLink") else ""
            check("E12 open-PR link rendered", "pull/12" in (href or ""), str(href))
            page.click("#wfInstallBtn")
            page.wait_for_timeout(900)
            check("E13 re-install reuses open PR (no duplicate)",
                  state.get("pr_count") == 1, str(state.get("pr_count")))

            # ---- Test F: failed run → concrete fix card ----
            state["fail_mode"] = True
            reopen()
            page.fill("#prUrl", "https://github.com/tester/demo/pull/2")
            page.click("#reviewForm button[type=submit]")
            page.wait_for_selector(".fix-card", state="visible", timeout=8000)
            check("F1 fix card shown on failure", page.is_visible(".fix-card"))
            fix_txt = page.inner_text(".fix-card")
            check("F2 missing-secret fix named", "NEBIUS_API_KEY" in fix_txt, fix_txt[:160])
            check("F3 gh secret command offered", "gh secret set" in fix_txt, fix_txt[:160])
            check("F4 log link present", "actions/runs/555" in page.inner_html(".fix-card"))
            check("F5 rerun button present", page.is_visible("#fixRerunBtn"))
            check("F6 failure did not double-dispatch", state["dispatched"] == 2, str(state["dispatched"]))
            state["fail_mode"] = False

            # ---- Test G: PR URL field live validation ----
            reopen()
            page.fill("#prUrl", "not a url")
            page.wait_for_timeout(150)
            check("G1 invalid URL marks field bad",
                  "bad" in (page.get_attribute("#urlState", "class") or ""),
                  page.get_attribute("#urlState", "class") or "(none)")
            page.fill("#prUrl", "https://github.com/tester/demo/pull/2")
            page.wait_for_timeout(150)
            check("G2 valid URL marks field ok",
                  "ok" in (page.get_attribute("#urlState", "class") or ""),
                  page.get_attribute("#urlState", "class") or "(none)")

            # ---- Test H: transient poll failure retries instead of dying ----
            state["pollFailOnce"] = 1
            reopen()
            page.fill("#prUrl", "https://github.com/tester/demo/pull/2")
            page.click("#reviewForm button[type=submit]")
            page.wait_for_selector("#liveResult", state="visible", timeout=45000)
            check("H1 run survives a failed poll (retry)", page.is_visible("#liveResult"))

            # ---- Test I: background run → topbar chip → results on click ----
            reopen()
            page.fill("#prUrl", "https://github.com/tester/demo/pull/2")
            page.click("#reviewForm button[type=submit]")
            page.wait_for_selector("#newReviewModal", state="visible")
            page.click("#newReviewModal .modal-close")
            page.wait_for_selector("#newReviewModal", state="hidden")
            page.wait_for_selector("#runChip.ready", state="visible", timeout=20000)
            chip_txt = page.inner_text("#runChip")
            check("I1 ready chip appears after background run", "Review ready" in chip_txt, chip_txt)
            page.click("#runChip")
            page.wait_for_selector("#liveResult", state="visible", timeout=5000)
            check("I2 chip click shows the result", page.is_visible("#liveResult"))
            check("I3 chip cleared after viewing", page.get_attribute("#runChip", "hidden") is not None)

            # ---- Test J: open-PR picker fills the URL ----
            reopen()
            page.fill("#prUrl", "https://github.com/tester/demo/pull/2")
            page.wait_for_selector("#prPicker:not([hidden])", timeout=5000)
            picker_txt = page.inner_text("#prPicker")
            check("J1 open PRs listed", "#7" in picker_txt and "healthcheck" in picker_txt, picker_txt[:120])
            page.click(".pr-chip")
            page.wait_for_timeout(200)
            check("J2 clicking a PR fills the URL",
                  page.input_value("#prUrl").endswith("/pull/7"), page.input_value("#prUrl"))
            check("J3 filled URL validates", "ok" in (page.get_attribute("#urlState", "class") or ""))
            page.click("#newReviewModal .modal-close")
            page.wait_for_selector("#newReviewModal", state="hidden")

            # ---- Test K: proof/visual-review status chip (merge gate) ----
            page.wait_for_function(
                "() => { const el = document.getElementById('proofStatus');"
                " return el && !el.hidden && /Proof check/.test(el.textContent); }",
                timeout=8000)
            st = page.evaluate("() => { const el = document.getElementById('proofStatus');"
                               " return {cls: el.className, txt: el.textContent, title: el.title}; }")
            check("K1 posted status chip renders pass state",
                  "ok" in st["cls"] and "pass" in st["txt"], str(st))
            check("K2 status description carried in title",
                  "3 issues" in st["title"], st["title"])
            state["status_mode"] = "fail"
            page.evaluate("__proofLive.refreshProofStatus()")
            page.wait_for_function(
                "() => { const el = document.getElementById('proofStatus');"
                " return el && /fail/.test(el.textContent); }", timeout=8000)
            st2 = page.evaluate("() => document.getElementById('proofStatus').className")
            check("K3 failure verdict renders bad chip", "bad" in st2, st2)
            state["status_mode"] = "none"
            page.evaluate("__proofLive.refreshProofStatus()")
            page.wait_for_function(
                "() => { const el = document.getElementById('proofStatus');"
                " return el && /not posted/.test(el.textContent); }", timeout=8000)
            st3 = page.evaluate("() => document.getElementById('proofStatus').className")
            check("K4 honest not-posted state", "none" in st3, st3)

            # ---- Test L: accessibility & keyboard ergonomics ----
            # Reset Chrome's sequential focus navigation starting point
            # (plain blur() keeps it at the last-focused element).
            page.evaluate("""() => {
              document.body.setAttribute('tabindex', '-1');
              document.body.focus();
              document.body.removeAttribute('tabindex');
            }""")
            page.keyboard.press("Tab")
            page.wait_for_timeout(250)
            first_stop = page.evaluate(
                "() => { const n = document.activeElement;"
                " return n ? (n.className || n.tagName) : null; }")
            skip_top = page.evaluate(
                "() => getComputedStyle(document.querySelector('.skip-link')).top")
            check("L1 skip link is the first tab stop and reveals on focus",
                  "skip-link" in (first_stop or "") and skip_top == "0px",
                  f"tab={first_stop} top={skip_top}")

            page.click("#newReviewBtn")
            page.wait_for_selector("#newReviewModal", state="visible")
            page.wait_for_timeout(150)
            ae = page.evaluate("() => document.activeElement && document.activeElement.id")
            check("L2 modal opens with focus on the PR input", ae == "prUrl", str(ae))
            ids = page.evaluate("""() => {
              const m = document.getElementById('newReviewModal');
              const nodes = [...m.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])')].filter(n => n.offsetParent !== null);
              const d = (n) => n.id || n.className || n.tagName;
              nodes[nodes.length - 1].focus();
              return { first: d(nodes[0]), last: d(nodes[nodes.length - 1]) };
            }""")
            page.keyboard.press("Tab")
            ae2 = page.evaluate(
                "() => { const n = document.activeElement;"
                " return n ? (n.id || n.className || n.tagName) : null; }")
            check("L3 focus wraps at the modal boundary",
                  ae2 == ids["first"], f"{ae2} vs {ids}")
            page.keyboard.press("Escape")
            page.wait_for_selector("#newReviewModal", state="hidden")
            ae3 = page.evaluate("() => document.activeElement && document.activeElement.id")
            check("L4 focus restored to the opener on close", ae3 == "newReviewBtn", str(ae3))
            page.evaluate("__proofShowView('Reviews')")
            page.wait_for_timeout(150)
            page.evaluate("""() => document.querySelector('.section-tabs [role="tab"]').focus()""")
            page.keyboard.press("ArrowRight")
            tabs_state = page.evaluate("""() => {
              const tabs = [...document.querySelectorAll('.section-tabs [role="tab"]')];
              const active = tabs.findIndex((t) => t.getAttribute('aria-selected') === 'true');
              const focused = document.activeElement && document.activeElement.dataset.tab;
              return { active, focused, count: tabs.length };
            }""")
            check("L5 arrow key moves and selects the next tab",
                  tabs_state["active"] == 1 and tabs_state["focused"] == "evidence",
                  str(tabs_state))
            page.evaluate("__proofLive.toast('integration check failed', 'error')")
            alert_txt = page.evaluate(
                """() => { const a = document.querySelector('#toastRegion [role="alert"]'); return a ? a.textContent : null; }""")
            check("L6 error toast carries role=alert",
                  bool(alert_txt) and "integration check failed" in alert_txt,
                  str(alert_txt))

            # ---- Test M: live metrics from the Actions runs API ----
            page.evaluate("__proofShowView('Metrics')")
            page.wait_for_function(
                "() => { const g = document.getElementById('metricsGrid');"
                " return g && /pipeline runs/i.test(g.innerText) && /LIVE/.test(g.innerText); }",
                timeout=8000)
            mt = page.inner_text("#metricsGrid")
            check("M1 metrics render LIVE from the runs API",
                  "22" in mt and "LIVE" in mt, mt[:140].replace("\n", " "))
            check("M2 success rate + avg computed from live runs",
                  "67%" in mt and "60s" in mt, mt[:140].replace("\n", " "))
            state["runs_fail"] = True
            page.evaluate("__proofShowView('Metrics')")
            page.wait_for_function(
                "() => { const g = document.getElementById('metricsGrid');"
                " return g && !/LIVE/.test(g.innerText) && /pipeline runs/i.test(g.innerText); }",
                timeout=8000)
            mt2 = page.inner_text("#metricsGrid")
            check("M3 API failure drops to a labeled non-live source",
                  "LIVE" not in mt2 and ("SNAPSHOT" in mt2 or "GITHUB" in mt2),
                  mt2[:140].replace("\n", " "))
            state["runs_fail"] = False

            # ---- Test N: laptop width (1366px @125% scaling = 1024 CSS px) ----
            # Regression: topbar overflowed by ~82px in this band -> horizontal
            # drag needed to reach the repo "Open" buttons. Must fit, no scroll.
            page.set_viewport_size({"width": 1024, "height": 768})
            page.evaluate("__proofShowView('Repositories')")
            page.wait_for_function("document.querySelectorAll('.repo-row a.btn').length >= 2", timeout=8000)
            page.wait_for_timeout(300)
            n = page.evaluate("""() => {
              const de = document.documentElement;
              const opens = [...document.querySelectorAll('.repo-row a.btn')];
              const open = opens[0].getBoundingClientRect();
              const actions = document.querySelector('.topbar-actions').getBoundingClientRect();
              return { scrollW: de.scrollWidth, clientW: de.clientWidth,
                       openRight: Math.round(open.right), inner: window.innerWidth,
                       actionsRight: Math.round(actions.right), openCount: opens.length };
            }""")
            check("N1 no horizontal overflow at laptop width (1024)",
                  n["scrollW"] <= n["clientW"] and n["actionsRight"] <= n["inner"], str(n))
            check("N2 repo Open button fully inside the viewport",
                  n["openRight"] <= n["inner"] and n["openCount"] >= 2, str(n))
            page.locator(".repo-row [data-prs]").first.click()
            page.wait_for_selector(".pr-pick", timeout=5000)
            check("N3 PR picker opens with no overflow at laptop width",
                  page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"))
            page.set_viewport_size({"width": 1440, "height": 900})
            page.wait_for_timeout(400)

            # ---- Test O: OAuth device-flow one-click connect (roadmap R3) ----
            # Modal exposes the authorize button even while PAT-connected.
            page.evaluate("__proofShowView('Repositories')")
            page.click("#connectBtn")
            page.wait_for_selector("#connectModal:not([hidden])", timeout=5000)
            check("O1 connect modal offers one-click authorize",
                  page.is_visible("#oauthConnectBtn")
                  and "Authorize with GitHub" in page.inner_text("#oauthConnectBtn"))
            # O2: honest not-configured state (no client id anywhere)
            page.evaluate("localStorage.removeItem('pixelproof.gh.client_id')")
            page.click("#oauthConnectBtn")
            page.wait_for_selector("#oauthStatus:not([hidden])", timeout=5000)
            s2 = page.inner_text("#oauthStatus")
            check("O2 missing client id is an honest setup message",
                  "client id" in s2 and "paste a token" in s2, s2[:120].replace("\n", " "))
            # O4: network/CORS failure falls back honestly (client id present)
            page.evaluate("localStorage.setItem('pixelproof.gh.client_id', 'test-client')")
            page.route("https://github.com/login/device/code",
                       lambda route: route.abort("failed"))
            page.click("#oauthConnectBtn")
            page.wait_for_function(
                "() => { const e = document.querySelector('#oauthStatus');"
                " return e && !e.hidden && /unavailable|blocked/.test(e.innerText); }",
                timeout=8000)
            check("O4 blocked authorize falls back to token path",
                  "paste a token" in page.inner_text("#oauthStatus").lower())
            page.unroute("https://github.com/login/device/code")
            # O3: full device flow — code shown, poll pending → token → connected
            state_oauth = {"polls": 0}

            def _device(route, request):
                # sync API → sync handler (async handlers never fulfill here)
                route.fulfill(status=200, content_type="application/json",
                              headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps({
                                  "device_code": "dev-code-123", "user_code": "WDJB-MJHT",
                                  "verification_uri": "https://github.com/login/device",
                                  "interval": 1, "expires_in": 900}))

            def _token(route, request):
                state_oauth["polls"] += 1
                body = ({"error": "authorization_pending"} if state_oauth["polls"] == 1
                        else {"access_token": "gho_oauth_test", "scope": "repo",
                              "token_type": "bearer"})
                route.fulfill(status=200, content_type="application/json",
                              headers={"Access-Control-Allow-Origin": "*"},
                              body=json.dumps(body))
            page.route("https://github.com/login/device/code", _device)
            page.route("https://github.com/login/oauth/access_token", _token)
            page.click("#oauthConnectBtn")
            page.wait_for_function(
                "() => { const e = document.querySelector('#oauthStatus');"
                " return e && e.innerText.includes('WDJB-MJHT'); }", timeout=8000)
            check("O3a device code displayed with verification link",
                  "github.com/login/device" in page.inner_text("#oauthStatus"))
            page.wait_for_function(
                "localStorage.getItem('pixelproof.gh.token') === 'gho_oauth_test'",
                timeout=12000)
            page.wait_for_function(
                "() => document.querySelector('#connectModal').hidden === true",
                timeout=8000)
            page.wait_for_function(
                "() => document.querySelector('#connectBtn')"
                ".textContent.includes('@tester')", timeout=8000)
            check("O3b poll exchanged code for token and connected",
                  state_oauth["polls"] >= 2,
                  f"polls={state_oauth['polls']}")
            page.unroute("https://github.com/login/oauth/access_token")
            page.unroute("https://github.com/login/device/code")

            # ---- Test P: notification bell shows short-form messages ----
            page.evaluate("__proofShowView('Repositories')")
            url_before = page.url
            page.click(".notification-btn")
            page.wait_for_selector("#notifPanel:not([hidden])", timeout=5000)
            check("P1 bell opens notification panel without leaving the page",
                  page.url == url_before and page.is_visible("#notifList"))
            p_items = page.eval_on_selector_all(
                ".notif-item",
                "els => els.map(e => ({href: e.href, text: e.innerText}))")
            check("P2 panel lists short-form review messages with repo#PR",
                  len(p_items) >= 1
                  and all("github.com" in it["href"] for it in p_items)
                  and "#" in p_items[0]["text"], str(p_items)[:160])
            with page.expect_popup() as p_pop:
                page.click(".notif-item")
            p_url = p_pop.value.url
            p_pop.value.close()
            check("P3 clicking a message opens GitHub", "github.com" in p_url, p_url)
            page.mouse.click(12, 420)
            page.wait_for_timeout(250)
            check("P4 panel closes on outside click",
                  page.get_attribute("#notifPanel", "hidden") is not None)

            browser.close()
    finally:
        server.terminate()

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run())
