"""Full option audit v2 — correct selectors + sequencing. Works local or deployed."""
import json
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8899/index.html"
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("PASS  " if cond else "FAIL  ") + name + (f"  [{detail}]" if detail and not cond else ""), flush=True)


def toasts(page):
    return [t.lower() for t in page.eval_on_selector_all(".toast", "els => els.map(e => e.innerText)")]


def _ensure_server():
    """Reuse an existing :8899 server, else spawn one for this run."""
    import urllib.request
    try:
        urllib.request.urlopen("http://localhost:8899/index.html", timeout=2)
        return None
    except Exception:
        pass
    proc = subprocess.Popen(
        [sys.executable, "-m", "http.server", "8899",
         "-d", str(Path(__file__).resolve().parent.parent / "landing")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    return proc


def run():
    server = _ensure_server()
    try:
        return _run_checks()
    finally:
        if server:
            server.terminate()


def _run_checks():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 950})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(SITE, wait_until="networkidle")
        try:
            page.wait_for_function(
                "document.getElementById('prTitle') && !document.getElementById('prTitle').textContent.includes('Loading')",
                timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(300)

        # ---- sidebar nav views ----
        for section, view in [("Overview", "view-overview"), ("Repositories", "view-repositories"),
                              ("Metrics", "view-metrics"), ("Guardrails", "view-guardrails"),
                              ("Integrations", "view-integrations")]:
            page.click(f'.nav-item[data-nav="{section}"]')
            page.wait_for_timeout(300)
            ok_view = page.evaluate(f"!document.getElementById('{view}').hidden")
            ok_active = page.evaluate(f"document.querySelector('.nav-item.active')?.dataset.nav === '{section}'")
            ok_review_hidden = page.evaluate("document.getElementById('reviews').hidden")
            check(f"nav {section} → view open, active, workspace hidden", ok_view and ok_active and ok_review_hidden)
        check("guardrails content (6 cards)", page.locator(".guard-card").count() == 6)
        try:
            page.wait_for_function(
                "document.getElementById('integGrid') && /wired in proof\\.yml|secret configured/i.test(document.getElementById('integGrid').innerText)",
                timeout=12000)
        except Exception:
            pass
        check("integrations content (4 cards)", page.locator(".integ-card").count() == 4)
        integ = page.inner_text("#integGrid")
        integ_l = integ.lower()
        check("composio card present", "composio" in integ_l, integ[:100].replace("\n", " "))
        check("integrations real status", "wired in proof.yml" in integ_l or "secret configured" in integ_l, integ[:80].replace("\n", " "))

        # repos demo + filter
        page.click('.nav-item[data-nav="Repositories"]')
        page.wait_for_timeout(300)
        try:
            page.wait_for_function("document.querySelectorAll('#repoList .repo-row').length >= 2", timeout=12000)
        except Exception:
            pass
        check("repos real rows", page.locator("#repoList .repo-row").count() >= 2)
        check("repos tag PUBLIC", page.inner_text("#repoTag").strip() == "PUBLIC", page.inner_text("#repoTag"))
        page.fill("#repoFilter", "demo")
        page.wait_for_timeout(200)
        n_vis = page.evaluate("[...document.querySelectorAll('#repoList .repo-row')].filter(r=>r.style.display!=='none').length")
        check("repo filter works", n_vis >= 1, str(n_vis))
        page.fill("#repoFilter", "")

        # metrics real
        page.click('.nav-item[data-nav="Metrics"]')
        try:
            page.wait_for_function(
                "document.getElementById('metricsGrid') && /pipeline runs/i.test(document.getElementById('metricsGrid').innerText)",
                timeout=12000)
        except Exception:
            pass
        mt = page.inner_text("#metricsGrid")
        check("metrics real tiles", "pipeline runs" in mt.lower() and any(ch.isdigit() for ch in mt), mt[:60].replace("\n", " "))

        # breadcrumbs
        page.click('.breadcrumbs a[href="#repositories"]')
        page.wait_for_timeout(300)
        check("breadcrumb → Repositories", page.evaluate("!document.getElementById('view-repositories').hidden"))
        page.click('#crumbRepo')
        page.wait_for_timeout(300)
        check("breadcrumb → Reviews workspace", page.evaluate("!document.getElementById('reviews').hidden"))

        # workspace switcher
        page.click("#wsBtn")
        page.wait_for_timeout(200)
        check("switcher popover opens", page.is_visible("#wsPopover"))
        page.click('[data-ws="showcase"]')
        page.wait_for_timeout(300)
        check("switcher showcase → Reviews + closes", page.evaluate("!document.getElementById('reviews').hidden")
              and not page.is_visible("#wsPopover"))

        # mode chip / honest post / rerun
        page.click("#modeChip")
        page.wait_for_timeout(250)
        check("mode chip real-source toast", any("real data" in t or "snapshot" in t for t in toasts(page)))
        page.click("#postReview")
        page.wait_for_timeout(400)
        check("post decision → connect gate", page.is_visible("#connectModal"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        page.click("#rerunBtn")
        page.wait_for_timeout(400)
        check("rerun → connect (disconnected)", page.is_visible("#connectModal"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

        # ---- workspace tabs & evidence (disconnected) ----
        for tab in ["review", "changes", "tests", "evidence"]:
            page.click(f'[data-tab="{tab}"]')
            page.wait_for_timeout(220)
            check(f"tab {tab}", page.get_attribute(f'[data-tab="{tab}"]', "aria-selected") == "true")
        page.click('[data-tab="review"]')
        page.wait_for_timeout(250)
        nvp = page.locator("[data-viewport-idx]").count()
        check("viewport pair buttons", nvp >= 1, str(nvp))
        if nvp > 0:
            if nvp > 1:
                page.click("[data-viewport-idx='1']")
                page.wait_for_timeout(250)
            page.click('[data-view="overlay"]')
            page.wait_for_timeout(200)
            check("overlay mode active", "active" in (page.get_attribute('[data-view="overlay"]', "class") or ""))
            page.click('[data-view="split"]')
            if nvp > 1:
                page.click("[data-viewport-idx='0']")
                page.wait_for_timeout(200)
            page.click("#expandEvidence")
            page.wait_for_timeout(250)
            check("lightbox opens", page.is_visible("#evidenceLightbox"))
        else:
            check("overlay mode active", False, "no pairs to view")
            check("lightbox opens", False, "no pairs to view")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        check("lightbox closes", not page.is_visible("#evidenceLightbox"))
        page.click("#copyEvidence")
        page.wait_for_timeout(250)
        check("copy evidence toast", any("copied" in t for t in toasts(page)))
        page.click('[data-tab="changes"]')
        page.wait_for_timeout(220)
        page.click("#copyPatch")
        page.wait_for_timeout(250)
        check("copy patch toast", any("copied" in t for t in toasts(page)))
        page.click('[data-tab="tests"]')
        page.wait_for_timeout(220)
        page.click("#copyLog")
        page.wait_for_timeout(250)
        check("copy log toast", any("copied" in t for t in toasts(page)))
        page.click('[data-tab="review"]')
        page.wait_for_timeout(220)
        page.click('[data-decision="approve"]')
        page.wait_for_timeout(200)
        check("decision approve selects", "selected" in (page.get_attribute('[data-decision="approve"]', "class") or ""))
        page.click("#shareBtn")
        page.wait_for_timeout(250)
        check("share toast", any("copied" in t for t in toasts(page)))

        # ---- command palette ----
        page.keyboard.press("Control+k")
        page.wait_for_timeout(300)
        check("⌘K opens palette", page.is_visible("#commandModal"))
        check("cmd current shows real review", "PR #" in page.inner_text("#cmdRecent"))
        page.click('[data-command="current"]')
        page.wait_for_timeout(300)
        check("cmd current → reviews view", page.evaluate("!document.getElementById('reviews').hidden"))
        for cmd in ["evidence", "rerun"]:
            page.keyboard.press("Control+k")
            page.wait_for_timeout(280)
            page.click(f'[data-command="{cmd}"]')
            page.wait_for_timeout(600)
            if cmd == "evidence":
                check("cmd evidence → review tab", page.get_attribute('[data-tab="review"]', "aria-selected") == "true"
                      and page.evaluate("!document.getElementById('reviews').hidden"))
            else:
                check("cmd rerun → connect (disconnected)", page.is_visible("#connectModal"))
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)

        # ---- topbar extras ----
        page.click("#commandTrigger")
        page.wait_for_timeout(250)
        check("command trigger opens", page.is_visible("#commandModal"))
        page.keyboard.press("Escape")
        page.click("#connectBtn")
        page.wait_for_timeout(250)
        check("connect opens", page.is_visible("#connectModal"))
        page.keyboard.press("Escape")
        page.click(".notification-btn")
        page.wait_for_selector("#notifPanel:not([hidden])", timeout=4000)
        check("bell opens notification panel in place", page.is_visible("#notifPanel"))
        notif = page.eval_on_selector_all(
            ".notif-item", "els => els.map(e => ({href: e.href, text: e.innerText}))")
        check("panel lists short-form review messages",
              len(notif) >= 1 and all("github.com" in it["href"] for it in notif)
              and "#" in notif[0]["text"], str(notif)[:160])
        with ctx.expect_page() as notif_pop:
            page.click(".notif-item")
        notif_url = notif_pop.value.url
        notif_pop.value.close()
        check("clicking a message opens the GitHub PR",
              "github.com" in notif_url and "pull" in notif_url, notif_url)
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        check("Escape closes the notification panel",
              page.get_attribute("#notifPanel", "hidden") is not None)
        page.click(".mini-avatar")
        page.wait_for_timeout(300)
        check("avatar → connect modal", page.is_visible("#connectModal"))
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)

        # ---- mobile drawer ----
        m = ctx.new_page()
        m.set_viewport_size({"width": 390, "height": 844})
        m.goto(SITE, wait_until="networkidle")
        m.wait_for_timeout(400)
        m.click("#menuBtn")
        m.wait_for_timeout(300)
        check("mobile menu opens", "open" in (m.get_attribute("#sidebar", "class") or ""))
        m.click("#closeSidebar")
        m.wait_for_timeout(300)
        check("mobile menu closes", "open" not in (m.get_attribute("#sidebar", "class") or ""))
        m.close()

        check("no JS errors", not errors, "; ".join(errors[:3]))
        browser.close()

    failed = [r for r in results if not r[1]]
    print(f"\n{SITE}\n{len(results) - len(failed)}/{len(results)} passed")
    for r in failed:
        print("  FAIL:", r[0])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(run())
