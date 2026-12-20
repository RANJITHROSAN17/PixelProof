(() => {
  "use strict";
  /* Nav views: Overview / Repositories / Metrics / Guardrails / Integrations.
     When GitHub is connected (Live Mode) the Repositories + Metrics views
     fetch real data through the same token-scoped client as live.js.
     Otherwise they render clearly-labeled demo content. */

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const live = () => window.__proofLive || null;

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function toast(message) {
    const region = $("#toastRegion");
    if (!region) return;
    const node = document.createElement("div");
    node.className = "toast";
    node.innerHTML = `<i><svg><use href="#i-check"/></svg></i><span>${esc(message)}</span>`;
    region.appendChild(node);
    window.setTimeout(() => {
      node.classList.add("out");
      window.setTimeout(() => node.remove(), 220);
    }, 3000);
  }

  function timeAgo(iso) {
    if (!iso) return "—";
    const s = (Date.now() - Date.parse(iso)) / 1000;
    if (s < 60) return "just now";
    if (s < 3600) return `${Math.floor(s / 60)}m ago`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
    if (s < 86400 * 30) return `${Math.floor(s / 86400)}d ago`;
    return new Date(iso).toLocaleDateString();
  }

  const DEMO_REPOS = [
    { full_name: "RANJITHROSAN17/pixelproof-demo-app", description: "Live demo target — bot reviews post on its pull requests", language: "HTML", stargazers_count: 3, updated_at: new Date(Date.now() - 86400000).toISOString(), real: true },
    { full_name: "RANJITHROSAN17/PixelProof", description: "Evidence-grounded PR review pipeline (this workspace's source)", language: "Python", stargazers_count: 12, updated_at: new Date(Date.now() - 3600000).toISOString(), real: true },
    { full_name: "orbit-labs/acme-web", description: "Marketing site — demo workspace · PR #482 lives here", language: "HTML", stargazers_count: 8, updated_at: new Date(Date.now() - 2 * 86400000).toISOString() },
    { full_name: "orbit-labs/storefront", description: "Demo checkout flow — PR #91 in review history", language: "TypeScript", stargazers_count: 21, updated_at: new Date(Date.now() - 5 * 86400000).toISOString() },
    { full_name: "orbit-labs/design-tokens", description: "Demo shared token package", language: "CSS", stargazers_count: 4, updated_at: new Date(Date.now() - 12 * 86400000).toISOString() },
  ];

  // ── Overview ─────────────────────────────────────────────────────
  function renderOverview() {
    const l = live();
    const review = l && l.getReview ? l.getReview() : null;
    const cards = [];
    if (review) {
      const p = review.parsed || {};
      const m = p.metrics || {};
      cards.push(`
        <div class="ov-card live">
          <div class="ov-label">Latest live run <span class="live-dot">● LIVE</span></div>
          <div class="ov-value sm">${esc(p.label || "Review posted")} · ${esc(review.slug)}#${review.pr}</div>
          <div class="ov-hint">Posted by ${esc(review.comment?.user || "github-actions[bot]")} ·
            <a href="${esc(review.comment?.url || review.run?.html_url || "#")}" target="_blank" rel="noopener">open on GitHub ↗</a></div>
        </div>
        <div class="ov-card live">
          <div class="ov-label">Run cost <span class="live-dot">● LIVE</span></div>
          <div class="ov-value">${esc(m.money || "—")}</div>
          <div class="ov-hint">${esc(m.tokens || "")} · ${esc(m.secs || "")} · Nemotron 3.5 Super VL</div>
        </div>
        <div class="ov-card live">
          <div class="ov-label">Visual change <span class="live-dot">● LIVE</span></div>
          <div class="ov-value">${esc(m.pct || "—")}</div>
          <div class="ov-hint">measured across ${(p.pairs || []).length} viewport pair(s)</div>
        </div>`);
    }
    cards.push(`
      <div class="ov-card">
        <div class="ov-label">Open review <span class="demo-tag">DEMO</span></div>
        <div class="ov-value sm">PR #482 · Changes requested</div>
        <div class="ov-hint">fix/mobile-nav on acme-web — workspace demo data</div>
      </div>
      <div class="ov-card">
        <div class="ov-label">Evidence packet <span class="demo-tag">DEMO</span></div>
        <div class="ov-value">4 / 4</div>
        <div class="ov-hint">tests · screenshots · pixel diff · advisories</div>
      </div>
      <div class="ov-card">
        <div class="ov-label">Model usage <span class="demo-tag">DEMO</span></div>
        <div class="ov-value">$0.0018</div>
        <div class="ov-hint">64.5k in / 2.2k out tokens · 8.1s</div>
      </div>
      <div class="ov-card">
        <div class="ov-label">Try the real thing</div>
        <div class="ov-value sm">Run a live review</div>
        <div class="ov-hint">Connect GitHub, pick any PR — the pipeline runs on Actions and the bot posts the review.</div>
      </div>`);
    $("#overviewGrid").innerHTML = cards.join("");
  }

  // ── Repositories ─────────────────────────────────────────────────
  let reposCache = null;

  function renderRepoRows(repos, isLive) {
    const list = $("#repoList");
    if (!repos.length) {
      list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">No repositories match</div></div></div>`;
      return;
    }
    list.innerHTML = repos
      .map((r, i) => {
        const name = r.full_name || r.name;
        const action = isLive
          ? `<button class="btn secondary" data-prs="${i}">Review a PR</button>`
          : r.real
            ? `<a class="btn secondary" href="https://github.com/${esc(name)}" target="_blank" rel="noopener">Open ↗</a>`
            : `<button class="btn secondary" data-open-connect>Go live</button>`;
        return `
        <div class="repo-row" data-name="${esc(name.toLowerCase())}">
          <span class="repo-ic"><svg><use href="#i-repo"/></svg></span>
          <div class="repo-main">
            <div class="repo-name">${esc(name)} ${r.private ? '<span class="priv">private</span>' : ""}</div>
            <div class="repo-desc">${esc(r.description || "No description provided")}</div>
            <div class="repo-meta">
              ${r.language ? `<i><span class="lang-dot"></span>${esc(r.language)}</i>` : ""}
              <i>★ ${r.stargazers_count ?? 0}</i>
              <i>updated ${timeAgo(r.updated_at)}</i>
            </div>
          </div>
          <div class="repo-act">${action}</div>
        </div>`;
      })
      .join("");

    $$("[data-prs]", list).forEach((button) =>
      button.addEventListener("click", () => void togglePrPicker(Number(button.dataset.prs), button))
    );
    $$("[data-open-connect]", list).forEach((button) =>
      button.addEventListener("click", () => (live() ? live().openConnect() : toast("Live Mode unavailable")))
    );
  }

  async function togglePrPicker(index, button) {
    const row = button.closest(".repo-row");
    const existing = row.parentElement.querySelector(".pr-pick");
    if (existing) {
      existing.remove();
      return;
    }
    $$(".pr-pick").forEach((el) => el.remove());
    const repo = reposCache[index];
    const picker = document.createElement("div");
    picker.className = "pr-pick";
    picker.innerHTML = `<div class="pr-empty">Loading open pull requests…</div>`;
    row.parentElement.insertBefore(picker, row.nextSibling);
    button.disabled = true;
    try {
      const pulls = await live().gh("GET", `/repos/${repo.full_name}/pulls?state=open&per_page=8`);
      if (!pulls.length) {
        picker.innerHTML = `<div class="pr-empty">No open pull requests in ${esc(repo.full_name)}.</div>`;
      } else {
        picker.innerHTML = "";
        pulls.forEach((pr) => {
          const item = document.createElement("button");
          item.type = "button";
          item.innerHTML = `<b>#${pr.number}</b><span>${esc(pr.title)}</span>`;
          item.addEventListener("click", () => {
            $("#prUrl").value = pr.html_url;
            $("#newReviewBtn").click();
          });
          picker.appendChild(item);
        });
      }
    } catch (error) {
      picker.innerHTML = `<div class="pr-empty">Couldn't load pull requests · ${esc(error.message)}</div>`;
    } finally {
      button.disabled = false;
    }
  }

  async function loadRepositories() {
    const l = live();
    const list = $("#repoList");
    const tag = $("#repoTag");
    const sub = $("#repoSub");
    if (l && l.isConnected && l.isConnected()) {
      tag.textContent = "LIVE";
      tag.classList.add("live");
      sub.textContent = `Your repositories as @${l.getUser() ? l.getUser().login : "you"} — pick one, choose an open PR, and dispatch a real review.`;
      if (reposCache) {
        renderRepoRows(reposCache, true);
        return;
      }
      list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">Loading repositories from GitHub…</div></div></div>`;
      try {
        reposCache = await l.gh("GET", "/user/repos?affiliation=owner,collaborator&sort=updated&per_page=30");
        renderRepoRows(reposCache, true);
      } catch (error) {
        list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">Couldn't load repositories</div><div class="repo-desc">${esc(error.message)}</div></div></div>`;
      }
    } else {
      tag.textContent = "DEMO";
      tag.classList.remove("live");
      sub.textContent = "Demo set shown below — connect GitHub to load your real repositories and pull requests.";
      renderRepoRows(DEMO_REPOS, false);
    }
  }

  // ── Metrics ──────────────────────────────────────────────────────
  function metricTile(label, value, hint, isLive) {
    return `<div class="ov-card${isLive ? " live" : ""}">
      <div class="ov-label">${esc(label)} ${isLive ? '<span class="live-dot">● LIVE</span>' : '<span class="demo-tag">DEMO</span>'}</div>
      <div class="ov-value">${esc(value)}</div>
      <div class="ov-hint">${esc(hint)}</div>
    </div>`;
  }

  async function loadMetrics() {
    const l = live();
    const grid = $("#metricsGrid");
    const bars = $("#metricsBars");
    const sub = $("#metricsSub");
    if (l && l.isConnected && l.isConnected()) {
      sub.textContent = "Real numbers from the PixelProof demo pipeline (GitHub Actions runs + PR reviews).";
      grid.innerHTML = metricTile("Loading", "…", "Fetching live run statistics", true);
      try {
        const runs = await l.gh("GET", "/repos/RANJITHROSAN17/pixelproof-demo-app/actions/runs?per_page=100");
        const rs = runs.workflow_runs || [];
        const done = rs.filter((r) => r.status === "completed");
        const ok = done.filter((r) => r.conclusion === "success").length;
        const durs = done.map((r) => (Date.parse(r.updated_at) - Date.parse(r.created_at)) / 1000).filter((d) => d > 0);
        const avg = durs.length ? Math.round(durs.reduce((a, b) => a + b, 0) / durs.length) : 0;
        const reviews = await l.gh("GET", "/repos/RANJITHROSAN17/pixelproof-demo-app/pulls/2/reviews?per_page=100");
        const bot = reviews.filter((r) => ((r.user || {}).login || "") === "github-actions[bot]").length;
        const rate = done.length ? Math.round((ok / done.length) * 100) : 0;
        grid.innerHTML =
          metricTile("Pipeline runs", String(rs.length), `${ok} succeeded · ${done.length - ok} failed`, true) +
          metricTile("Success rate", `${rate}%`, "completed runs, all-time", true) +
          metricTile("Avg run time", `${avg}s`, "dispatch → conclusion", true) +
          metricTile("Bot reviews on PR #2", String(bot), "posted by github-actions[bot]", true);
        const last5 = rs.slice(0, 5).reverse();
        bars.innerHTML = `<h3>Last runs</h3>` + (last5.length
          ? last5.map((r) => {
              const good = r.conclusion === "success";
              return `<div class="mbar"><span>#${r.run_number} · ${esc(r.event)}</span>
                <span class="track"><i style="width:${good ? 100 : 40}%;background:${good ? "var(--green)" : "var(--red)"}"></i></span>
                <b>${good ? "OK" : r.conclusion === "failure" ? "FAIL" : esc(r.conclusion || r.status)}</b></div>`;
            }).join("")
          : `<div class="mbar"><span>No runs yet</span><span class="track"><i style="width:0"></i></span><b>—</b></div>`);
      } catch (error) {
        grid.innerHTML = metricTile("Couldn't load", "—", error.message, true);
        bars.innerHTML = "";
      }
    } else {
      sub.textContent = "Demo statistics — connect GitHub for real run numbers from the demo repo.";
      grid.innerHTML =
        metricTile("Reviews run", "43 / 100", "demo workspace, this month", false) +
        metricTile("Pass rate", "91%", "approved without changes (demo)", false) +
        metricTile("Avg run time", "8.4s", "demo local pipeline", false) +
        metricTile("Avg cost / review", "$0.0019", "Nemotron 3.5 Super VL (demo)", false);
      bars.innerHTML = `<h3>Evidence types per review</h3>
        <div class="mbar"><span>Test results</span><span class="track"><i style="width:100%"></i></span><b>100%</b></div>
        <div class="mbar"><span>Screenshot pairs</span><span class="track"><i style="width:96%"></i></span><b>96%</b></div>
        <div class="mbar"><span>Pixel measurements</span><span class="track"><i style="width:94%"></i></span><b>94%</b></div>
        <div class="mbar"><span>Advisory checks</span><span class="track"><i style="width:38%"></i></span><b>38%</b></div>`;
    }
  }

  // ── Integrations ─────────────────────────────────────────────────
  function renderIntegrations() {
    const l = live();
    const connected = !!(l && l.isConnected && l.isConnected());
    const user = l && l.getUser ? l.getUser() : null;
    $("#integGrid").innerHTML = `
      <div class="integ-card">
        <div class="ic-head">
          <span class="ic-name"><svg><use href="#i-github"/></svg>GitHub · Live Mode</span>
          <span class="integ-status ${connected ? "on" : "off"}">${connected ? `connected @${esc(user ? user.login : "")}` : "not connected"}</span>
        </div>
        <p>${connected
          ? "Token stored in this browser only and sent exclusively to api.github.com. Dispatches real Actions runs and posts your decisions."
          : "Connect a PAT (repo scope) to dispatch real reviews from this browser. The token never leaves localStorage except for api.github.com."}</p>
        <div class="ic-foot">
          ${connected
            ? `<button class="btn secondary" data-integ="review">Run a review</button><button class="btn secondary" data-integ="disconnect">Disconnect</button>`
            : `<button class="btn primary" data-integ="connect"><svg><use href="#i-github"/></svg>Connect GitHub</button>`}
          <a href="https://github.com/settings/tokens" target="_blank" rel="noopener"><code>create token</code></a>
        </div>
      </div>
      <div class="integ-card">
        <div class="ic-head">
          <span class="ic-name"><svg><use href="#i-spark"/></svg>Nebius Token Factory</span>
          <span class="integ-status on">configured</span>
        </div>
        <p>nvidia/Nemotron-3.5-Super-VL writes every review from the evidence packet. The key lives in the Actions secret (demo repo) and local .env — it never reaches the browser.</p>
        <div class="ic-foot"><a href="https://docs.tokenfactory.nebius.com" target="_blank" rel="noopener"><code>docs.tokenfactory.nebius.com</code></a></div>
      </div>
      <div class="integ-card">
        <div class="ic-head">
          <span class="ic-name"><svg><use href="#i-shield"/></svg>Tavily · advisories</span>
          <span class="integ-status on">configured</span>
        </div>
        <p>Search endpoint checks changed dependencies for CVEs/advisories (evidence #4). Wired via TAVILY_API_KEY in Actions secrets; the step skips gracefully without a key.</p>
        <div class="ic-foot"><a href="https://www.tavily.com" target="_blank" rel="noopener"><code>tavily.com</code></a></div>
      </div>`;
    $$("[data-integ]").forEach((button) =>
      button.addEventListener("click", () => {
        const action = button.dataset.integ;
        if (action === "connect") l && l.openConnect();
        else if (action === "review") $("#newReviewBtn").click();
        else if (action === "disconnect") {
          localStorage.removeItem("pixelproof.gh.token");
          if (l && l.refreshAuth) l.refreshAuth();
          toast("GitHub disconnected");
          renderIntegrations();
        }
      })
    );
  }

  // ── dispatch from app.js ─────────────────────────────────────────
  function onShow(section) {
    try {
      if (section === "Overview") renderOverview();
      else if (section === "Repositories") void loadRepositories();
      else if (section === "Metrics") void loadMetrics();
      else if (section === "Integrations") renderIntegrations();
      // Guardrails is static markup — nothing to fetch.
    } catch (error) {
      console.warn("view render failed:", section, error);
    }
  }

  window.__proofViews = { onShow };

  // ── wiring ───────────────────────────────────────────────────────
  function init() {
    $$("[data-open-review]").forEach((button) =>
      button.addEventListener("click", () => $("#newReviewBtn").click())
    );

    const filter = $("#repoFilter");
    if (filter) {
      filter.addEventListener("input", () => {
        const q = filter.value.trim().toLowerCase();
        $$("#repoList .repo-row").forEach((row) => {
          row.style.display = !q || (row.dataset.name || "").includes(q) ? "" : "none";
        });
      });
    }

    // workspace switcher popover
    const wsBtn = $("#wsBtn");
    const wsPopover = $("#wsPopover");
    if (wsBtn && wsPopover) {
      wsBtn.addEventListener("click", (event) => {
        event.stopPropagation();
        const open = wsPopover.hidden;
        wsPopover.hidden = !open;
        wsBtn.setAttribute("aria-expanded", String(open));
      });
      document.addEventListener("click", (event) => {
        if (!wsPopover.hidden && !wsPopover.contains(event.target) && event.target !== wsBtn) {
          wsPopover.hidden = true;
          wsBtn.setAttribute("aria-expanded", "false");
        }
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !wsPopover.hidden) {
          wsPopover.hidden = true;
          wsBtn.setAttribute("aria-expanded", "false");
        }
      });
      $$("[data-ws]", wsPopover).forEach((item) =>
        item.addEventListener("click", () => {
          wsPopover.hidden = true;
          wsBtn.setAttribute("aria-expanded", "false");
          if (item.dataset.ws === "demo") {
            if (window.__proofShowView) window.__proofShowView("Reviews");
            toast("Showing the demo workspace");
          } else {
            const l = live();
            if (l && l.isConnected && l.isConnected()) {
              if (window.__proofShowView) window.__proofShowView("Repositories");
            } else if (l) {
              l.openConnect();
            }
          }
        })
      );
    }

    const chip = $("#modeChip");
    if (chip) {
      chip.addEventListener("click", () => {
        const l = live();
        const review = l && l.getReview ? l.getReview() : null;
        if (review) toast(`Live: ${review.slug}#${review.pr} rendered from GitHub Actions`);
        else toast("Demo data — connect GitHub and run a live review to flip this chip to LIVE");
      });
    }

    document.addEventListener("proof:auth", () => {
      const visible = $$(".app-view").find((v) => !v.hidden);
      if (visible) onShow(visible.id.replace("view-", "").replace(/^\w/, (c) => c.toUpperCase()));
    });

    // initial route from hash (app.js may have run before this file loaded)
    const hash = location.hash.replace("#", "").toLowerCase();
    const map = { overview: "Overview", repositories: "Repositories", metrics: "Metrics", guardrails: "Guardrails", integrations: "Integrations" };
    if (map[hash] && window.__proofShowView) window.__proofShowView(map[hash]);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
