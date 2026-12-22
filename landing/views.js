(() => {
  "use strict";
  /* Nav views: Overview / Repositories / Metrics / Guardrails / Integrations.
     Everything is fetched from api.github.com (real data) — via the user's
     token when connected, otherwise public unauthenticated reads of the
     showcase repositories. No fixture data exists in this file. */

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const live = () => window.__proofLive || null;
  const data = () => window.__proofData || null;

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function toast(message) {
    const region = $("#toastRegion");
    if (!region) return;
    const node = document.createElement("div");
    node.className = "toast";
    node.innerHTML = `<i><svg><use href="#i-check"/></svg></i><span>${esc(message)}</span>`;
    region.appendChild(node);
    window.setTimeout(() => { node.classList.add("out"); window.setTimeout(() => node.remove(), 220); }, 3000);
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

  function srcTag(source) {
    if (source === "live") return '<span class="live-dot">● LIVE</span>';
    if (source === "snapshot") return '<span class="src-tag">SNAPSHOT</span>';
    return '<span class="src-tag">GITHUB</span>';
  }

  function relTime(iso) {
    if (!iso) return "";
    const s = (Date.now() - Date.parse(iso)) / 1000;
    if (!isFinite(s) || s < 0) return "";
    if (s < 60) return "just now";
    if (s < 3600) return `${Math.floor(s / 60)}m ago`;
    if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
    return `${Math.floor(s / 86400)}d ago`;
  }

  // ── Overview ─────────────────────────────────────────────────────
  async function renderOverview() {
    const grid = $("#overviewGrid");
    if (!grid) return;
    grid.innerHTML = `<div class="ov-card"><div class="ov-label">Loading</div><div class="ov-value sm">Fetching the latest review from GitHub…</div></div>`;
    try {
      const ws = window.__proofWorkspace && window.__proofWorkspace.getContext();
      const ctx = ws || await data().loadShowcase();
      const r = ctx.review;
      const p = r.parsed;
      const m = p.metrics || {};
      const cls = /approve|clean|looks good/i.test(p.label) ? "pass" : /block|request/i.test(p.label) ? "fail" : "neutral";
      const verdictWord = { pass: "Approved", fail: "Changes requested", warn: "Needs attention", neutral: "Reviewed" }[cls] || p.label;
      const sentences = (p.summary || "").trim().split(/(?<=[.!?])\s+/).filter(Boolean);
      const head = sentences[0] || p.label;
      const commentUrl = (r.comment && r.comment.url) || `https://github.com/${r.slug}/pull/${r.pr}`;
      const posted = r.comment && r.comment.created_at ? relTime(r.comment.created_at) : "";
      const signals = [p.pairs.length, p.tests, p.issues.some((i) => i.file), /advisor|cve/i.test(p.summary + p.costLine)].filter(Boolean).length;
      const cards = [
        `<div class="ov-card ov-hero ${cls}">
          <div class="ov-hero-top">
            <span class="ov-verdict ${cls}">${esc(verdictWord)}</span>
            ${srcTag(ctx.source)}
            ${posted ? `<time>${esc(posted)}</time>` : ""}
          </div>
          <div class="ov-hero-title">${esc(p.label)} <span>· ${esc(r.slug.split("/")[1])}#${r.pr}</span></div>
          <p class="ov-hero-summary">${esc(head)}</p>
          <div class="ov-actions">
            <a class="btn primary" href="${esc(commentUrl)}" target="_blank" rel="noopener noreferrer">Open review on GitHub ↗</a>
            <button type="button" class="btn secondary" data-open-review>Run a review</button>
            <a class="btn secondary" href="https://github.com/${esc(r.slug)}/actions" target="_blank" rel="noopener noreferrer">Pipeline ↗</a>
          </div>
        </div>`,
        `<div class="ov-card live">
          <div class="ov-label">Run cost ${srcTag(ctx.source)}</div>
          <div class="ov-value">${esc(m.money || "—")}</div>
          <div class="ov-hint">${esc([m.tokens, m.secs].filter(Boolean).join(" · ") || "cost line in review")} · Nemotron 3.5 Super VL</div>
        </div>`,
        `<div class="ov-card live">
          <div class="ov-label">Visual change ${srcTag(ctx.source)}</div>
          <div class="ov-value">${esc(m.pct || "—")}</div>
          <div class="ov-hint">measured across ${p.pairs.length} screenshot pair${p.pairs.length === 1 ? "" : "s"}</div>
        </div>`,
        `<div class="ov-card">
          <div class="ov-label">Evidence packet</div>
          <div class="ov-value">${signals} / 4</div>
          <div class="ov-hint">tests · screenshots · code · advisories present in this review</div>
        </div>`,
        `<div class="ov-card">
          <div class="ov-label">Pipeline</div>
          <div class="ov-value">${ctx.runsTotal != null ? ctx.runsTotal : "—"}</div>
          <div class="ov-hint">${r.run ? `latest run #${r.run.run_number} · ${esc(r.run.conclusion || r.run.status)}` : "workflow runs on the showcase repo"}
            · <a href="https://github.com/${esc(r.slug)}/actions" target="_blank" rel="noopener">Actions ↗</a></div>
        </div>`,
        `<div class="ov-card ov-steps">
          <div class="ov-label">How it works</div>
          <ol class="ov-steps-list">
            <li><b>1</b> Pick any public pull request → dispatch on GitHub Actions</li>
            <li><b>2</b> Install · test · screenshot every route before &amp; after</li>
            <li><b>3</b> Nemotron reviews with measured evidence, posts to the PR</li>
          </ol>
          <div class="ov-hint">Every claim cites a diff line, a test result, or a measured pixel change. <b data-open-review role="button" tabindex="0">Open the runner →</b></div>
        </div>`,
      ];
      grid.innerHTML = cards.join("");
      $$("[data-open-review]", grid).forEach((b) => {
        b.addEventListener("click", () => $("#newReviewBtn").click());
        b.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#newReviewBtn").click(); } });
      });
    } catch (error) {
      grid.innerHTML = `<div class="ov-card"><div class="ov-label">Unavailable</div><div class="ov-value sm">${esc(error.message)}</div><div class="ov-hint">GitHub could not be reached from this browser.</div></div>`;
    }
  }

  // ── Repositories ─────────────────────────────────────────────────
  let reposCache = null;
  let reposMode = null;

  function renderRepoRows(repos, mode) {
    const list = $("#repoList");
    if (!repos.length) {
      list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">No repositories match</div></div></div>`;
      return;
    }
    list.innerHTML = repos
      .map((r, i) => {
        const name = r.full_name || r.name;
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
          <div class="repo-act">
            <button class="btn secondary" data-prs="${i}">Review a PR</button>
            <a class="btn secondary" href="https://github.com/${esc(name)}" target="_blank" rel="noopener">Open ↗</a>
          </div>
        </div>`;
      })
      .join("");

    $$("[data-prs]", list).forEach((button) =>
      button.addEventListener("click", () => void togglePrPicker(Number(button.dataset.prs), button))
    );
  }

  async function togglePrPicker(index, button) {
    const row = button.closest(".repo-row");
    const existing = row.parentElement.querySelector(".pr-pick");
    if (existing) { existing.remove(); return; }
    $$(".pr-pick").forEach((el) => el.remove());
    const repo = reposCache[index];
    const picker = document.createElement("div");
    picker.className = "pr-pick";
    picker.innerHTML = `<div class="pr-empty">Loading open pull requests…</div>`;
    row.parentElement.insertBefore(picker, row.nextSibling);
    button.disabled = true;
    try {
      const pulls = await data().loadOpenPulls(repo.full_name);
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
    const connected = !!(l && l.isConnected && l.isConnected());
    const mode = connected ? "user" : "public";
    if (reposCache && reposMode === mode) { renderRepoRows(reposCache, mode); return; }
    reposMode = mode;
    if (connected) {
      tag.textContent = "LIVE";
      tag.classList.add("live");
      sub.textContent = `Your repositories as @${l.getUser() ? l.getUser().login : "you"} — pick one, choose an open PR, and dispatch a real review.`;
      list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">Loading repositories from GitHub…</div></div></div>`;
      try {
        reposCache = await data().loadUserRepos();
        renderRepoRows(reposCache, mode);
      } catch (error) {
        list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">Couldn't load repositories</div><div class="repo-desc">${esc(error.message)}</div></div></div>`;
      }
    } else {
      tag.textContent = "PUBLIC";
      tag.classList.remove("live");
      sub.textContent = `Public repositories of @${data().SHOWCASE_OWNER} — pick one, choose an open PR, and dispatch a real review (GitHub sign-in requested at dispatch).`;
      list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">Loading public repositories from GitHub…</div></div></div>`;
      try {
        reposCache = await data().loadPublicRepos();
        renderRepoRows(reposCache, mode);
      } catch (error) {
        list.innerHTML = `<div class="repo-row"><div class="repo-main"><div class="repo-name">Couldn't load repositories</div><div class="repo-desc">${esc(error.message)}</div></div></div>`;
      }
    }
  }

  // ── Metrics ──────────────────────────────────────────────────────
  function metricTile(label, value, hint, source) {
    return `<div class="ov-card live">
      <div class="ov-label">${esc(label)} ${srcTag(source)}</div>
      <div class="ov-value">${esc(value)}</div>
      <div class="ov-hint">${esc(hint)}</div>
    </div>`;
  }

  async function loadMetrics() {
    const grid = $("#metricsGrid");
    const bars = $("#metricsBars");
    const sub = $("#metricsSub");
    grid.innerHTML = metricTile("Loading", "…", "Fetching run statistics from GitHub", "public");
    try {
      const ctx = await data().loadShowcase();
      const snapSource = ctx.source;
      let rs = ctx.runs || [];
      let runsTotal = ctx.runsTotal;
      let runSource = ctx.source;
      // Live first: real Actions runs via the API; snapshot only as a
      // labeled fallback (quota/offline) — numbers are never invented.
      const l = live();
      if (l && l.fetchRunStats) {
        try {
          const stats = await l.fetchRunStats();
          rs = stats.runs;
          runsTotal = stats.runsTotal;
          runSource = stats.source;
        } catch (_) { /* fall back to the committed snapshot below */ }
      }
      sub.textContent = runSource === "live"
        ? "Live from the GitHub Actions runs API (30-run window) on the showcase pipeline."
        : "Committed snapshot — the live runs API was unreachable (quota/offline). Real, timestamped numbers; never invented.";
      const done = rs.filter((r) => r.status === "completed");
      const ok = done.filter((r) => r.conclusion === "success").length;
      const durs = done.map((r) => (Date.parse(r.updated_at) - Date.parse(r.created_at)) / 1000).filter((d) => d > 0);
      const avg = durs.length ? Math.round(durs.reduce((a, b) => a + b, 0) / durs.length) : 0;
      const rate = done.length ? Math.round((ok / done.length) * 100) : 0;
      const botReviews = ctx.prs ? ctx.prs.length : 0;
      grid.innerHTML =
        metricTile("Pipeline runs", String(runsTotal), `${ok} succeeded · ${done.length - ok} failed in last ${rs.length}`, runSource) +
        metricTile("Success rate", `${rate}%`, "completed runs in fetched window", runSource) +
        metricTile("Avg run time", `${avg}s`, "dispatch → conclusion", runSource) +
        metricTile("Pull requests", String(botReviews), `${ctx.openCount} open · ${ctx.prs.length - ctx.openCount} closed/merged`, snapSource);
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
      grid.innerHTML = metricTile("Couldn't load", "—", error.message, "snapshot");
      bars.innerHTML = "";
      sub.textContent = "Run statistics unavailable — showing no numbers rather than invented ones.";
    }
  }

  // ── Integrations ─────────────────────────────────────────────────
  async function renderIntegrations() {
    const l = live();
    const connected = !!(l && l.isConnected && l.isConnected());
    const user = l && l.getUser ? l.getUser() : null;
    const grid = $("#integGrid");
    grid.innerHTML = `<div class="integ-card"><p>Loading integration status from GitHub…</p></div>`;

    const [workflowText, secretNames] = await Promise.all([
      data().loadWorkflow(),
      connected ? data().loadSecretNames() : Promise.resolve(null),
    ]);
    const wfNebius = !!workflowText && /NEBIUS_API_KEY/.test(workflowText);
    const wfTavily = !!workflowText && /TAVILY_API_KEY/.test(workflowText);
    const wfComposio = !!workflowText && /COMPOSIO_API_KEY/.test(workflowText);
    const hasNebiusSecret = Array.isArray(secretNames) && secretNames.includes("NEBIUS_API_KEY");
    const hasTavilySecret = Array.isArray(secretNames) && secretNames.includes("TAVILY_API_KEY");
    const hasComposioSecret = Array.isArray(secretNames) && secretNames.includes("COMPOSIO_API_KEY");
    const integStatus = (liveNow, wired) => liveNow
      ? '<span class="integ-status on">secret configured</span>'
      : wired ? '<span class="integ-status on">wired in proof.yml</span>'
      : '<span class="integ-status off">not configured</span>';
    const wfLink = `<a href="https://github.com/${esc(data().DEFAULT_REPO)}/blob/main/.github/workflows/proof.yml" target="_blank" rel="noopener"><code>proof.yml ↗</code></a>`;

    const nebStatus = integStatus(hasNebiusSecret, wfNebius);
    const tavStatus = integStatus(hasTavilySecret, wfTavily);
    const compStatus = integStatus(hasComposioSecret, wfComposio);

    grid.innerHTML = `
      <div class="integ-card">
        <div class="ic-head">
          <span class="ic-name"><svg><use href="#i-github"/></svg>GitHub · Live Mode</span>
          <span class="integ-status ${connected ? "on" : "off"}">${connected ? `connected @${esc(user ? user.login : "")}` : "public reads only"}</span>
        </div>
        <p>${connected
          ? "Token stored in this browser only and sent exclusively to api.github.com. Dispatches real Actions runs and posts your decisions."
          : "Browsing real GitHub data without a token (public API). Connect a PAT (repo scope) to dispatch reviews and post decisions."}</p>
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
          ${nebStatus}
        </div>
        <p>nvidia/Nemotron-3.5-Super-VL writes every review from the evidence packet. ${hasNebiusSecret ? "NEBIUS_API_KEY is present in this repository's Actions secrets (names only — values are never readable from the browser)." : "The key lives in the Actions secret and local .env — it never reaches the browser."}</p>
        <div class="ic-foot">${wfLink}<a href="https://docs.tokenfactory.nebius.com" target="_blank" rel="noopener"><code>docs.tokenfactory.nebius.com</code></a></div>
      </div>
      <div class="integ-card">
        <div class="ic-head">
          <span class="ic-name"><svg><use href="#i-shield"/></svg>Tavily · advisories</span>
          ${tavStatus}
        </div>
        <p><strong>Search + Extract endpoints</strong>: Search finds CVE/advisory hits for changed dependencies, Extract pulls the advisory page text for citation (evidence #4). ${hasTavilySecret ? "TAVILY_API_KEY is present in Actions secrets (name only)." : "Wired via TAVILY_API_KEY in Actions secrets; the step skips gracefully without a key."}</p>
        <div class="ic-foot">${wfLink}<a href="https://www.tavily.com" target="_blank" rel="noopener"><code>tavily.com</code></a></div>
      </div>
      <div class="integ-card">
        <div class="ic-head">
          <span class="ic-name"><svg><use href="#i-plug"/></svg>Composio · notifications</span>
          ${compStatus}
        </div>
        <p>After each review posts, the pipeline pushes the verdict to a connected app (Slack default) through Composio's tools API — and with <code>PROOF_FOLLOWUP_ISSUE=1</code>, a changes-requested verdict <strong>creates a GitHub issue with every finding</strong> (GitHub toolkit). ${hasComposioSecret ? "COMPOSIO_API_KEY is present in Actions secrets (name only)." : "Requires the COMPOSIO_API_KEY secret"} and an account connected in the Composio dashboard for user <code>pixelproof</code>. Skips honestly when either is missing.</p>
        <div class="ic-foot">${wfLink}<a href="https://app.composio.dev" target="_blank" rel="noopener"><code>app.composio.dev</code></a></div>
      </div>`;

    $$("[data-integ]").forEach((button) =>
      button.addEventListener("click", () => {
        const action = button.dataset.integ;
        if (action === "connect") l && l.openConnect();
        else if (action === "review") $("#newReviewBtn").click();
        else if (action === "disconnect") {
          localStorage.removeItem("pixelproof.gh.token");
          if (l && l.refreshAuth) l.refreshAuth();
          reposCache = null; reposMode = null;
          toast("GitHub disconnected");
          renderIntegrations();
        }
      })
    );
  }

  // ── dispatch from app.js ─────────────────────────────────────────
  function onShow(section) {
    try {
      if (section === "Overview") void renderOverview();
      else if (section === "Repositories") void loadRepositories();
      else if (section === "Metrics") void loadMetrics();
      else if (section === "Integrations") void renderIntegrations();
      // Guardrails is static product documentation with source links.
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

    // workspace switcher popover — real destinations only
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
          if (item.dataset.ws === "showcase") {
            if (window.__proofShowView) window.__proofShowView("Reviews");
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

    document.addEventListener("proof:auth", () => {
      const l = live();
      const state = $("#wsLiveState");
      if (state && l) {
        state.textContent = l.isConnected()
          ? `@${l.getUser() ? l.getUser().login : "you"} · connected`
          : "Connect to open your real repositories";
      }
      reposCache = null; reposMode = null;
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
