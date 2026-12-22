(() => {
  "use strict";
  /* Live Mode — real GitHub-backed reviews.
     Token lives in localStorage only and is sent exclusively to api.github.com.
     Execution happens on GitHub Actions (the workflow's own secrets never reach
     the browser); this file dispatches the workflow, polls the run, parses the
     bot's posted review and can post a real human decision back to the PR. */

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const TOKEN_KEY = "pixelproof.gh.token";
  const API = "https://api.github.com";

  const state = {
    user: null,
    pendingStart: null,
    poll: null,
    pollErrors: 0,
    run: null,
    repoMeta: null,
    review: null,
    posting: false,
    scopes: "",
    chipMode: null,
    sessionRuns: new Set(),
    setupPoll: null,
    startSeq: 0,
    sessionCost: 0,
  };
  const DECISIONS_KEY = "pixelproof.decisions.v1";
  const prPickerCache = {};

  // ---------- helpers -----------------------------------------------------
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function toast(message, kind, action) {
    const region = $("#toastRegion");
    if (!region) return;
    const node = document.createElement("div");
    node.className = "toast" + (kind === "error" ? " error" : "");
    if (kind === "error") node.setAttribute("role", "alert"); // assertive failures
    node.innerHTML = `<i><svg><use href="#${kind === "error" ? "i-x" : "i-check"}"/></svg></i><span>${esc(message)}</span>` +
      (action ? `<button type="button" class="toast-action">${esc(action.label)}</button>` : "");
    if (action) {
      node.querySelector(".toast-action").addEventListener("click", () => {
        node.remove();
        action.onClick();
      });
    }
    region.appendChild(node);
    window.setTimeout(() => {
      node.classList.add("out");
      window.setTimeout(() => node.remove(), 220);
    }, action ? 6000 : 3200);
  }

  const token = {
    get: () => localStorage.getItem(TOKEN_KEY) || "",
    set: (value) => localStorage.setItem(TOKEN_KEY, value),
    clear: () => localStorage.removeItem(TOKEN_KEY),
  };

  // ---------- OAuth device flow (one-click connect) ----------------------
  // Static-site-safe: form-encoded POSTs (GitHub documents no CORS preflight
  // support, so we use simple requests the browser sends without one).
  // Client id is public by design: meta tag → ?client_id= → localStorage.
  const OAUTH = {
    clientIdKey: "pixelproof.gh.client_id",
    pollTimer: null,
    clientId() {
      try {
        const q = new URL(window.location.href).searchParams.get("client_id");
        if (q) { localStorage.setItem(this.clientIdKey, q); return q; }
      } catch (_) { /* file: URLs etc. */ }
      const meta = document.querySelector('meta[name="proof-client-id"]');
      if (meta && meta.content.trim()) return meta.content.trim();
      try { return localStorage.getItem(this.clientIdKey) || ""; } catch (_) { return ""; }
    },
    stop() {
      if (this.pollTimer) { clearInterval(this.pollTimer); this.pollTimer = null; }
      const btn = $("#oauthConnectBtn");
      if (btn) btn.disabled = false;
    },
  };

  function setOauthStatus(html, isError) {
    const el = $("#oauthStatus");
    if (!el) return;
    el.hidden = false;
    el.innerHTML = html;
    el.classList.toggle("error", !!isError);
  }

  async function githubPost(url, params) {
    const res = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/x-www-form-urlencoded",
        Accept: "application/json",
      },
      body: new URLSearchParams(params).toString(),
    });
    let data = {};
    try { data = await res.json(); } catch (_) { /* non-JSON body */ }
    return { ok: res.ok, data };
  }

  async function startOauthConnect() {
    const clientId = OAUTH.clientId();
    if (!clientId) {
      setOauthStatus(
        'OAuth client id not set — reopen this page with <code>?client_id=YOUR_ID</code> ' +
        '(register an OAuth app with device flow enabled; README → Live Mode) ' +
        'or paste a token below.', true);
      return;
    }
    const btn = $("#oauthConnectBtn");
    btn.disabled = true;
    setOauthStatus("Requesting a device code…", false);
    let dev;
    try {
      const r = await githubPost("https://github.com/login/device/code", {
        client_id: clientId, scope: "repo read:user",
      });
      dev = r.data;
      if (!r.ok || !dev.device_code) throw new Error(`HTTP ${r.status || "blocked"}`);
    } catch (error) {
      OAUTH.stop();
      setOauthStatus(
        `Authorization unavailable · ${esc(error.message)} — this browser or network ` +
        "blocked the request. Paste a token below instead.", true);
      return;
    }
    const uri = dev.verification_uri || "https://github.com/login/device";
    const code = dev.user_code || "";
    const interval = Math.max(1, Number(dev.interval) || 5) * 1000;
    const deadline = Date.now() + (Number(dev.expires_in) || 900) * 1000;
    setOauthStatus(
      `<strong class="oauth-code">${esc(code)}</strong>` +
      ` open <a href="${esc(uri)}" target="_blank" rel="noopener noreferrer">${esc(uri)}</a>` +
      ", enter the code and approve. <span class=\"oauth-wait\">waiting for approval…</span> " +
      '<button type="button" class="btn-link" id="oauthCancelBtn">Cancel</button>', false);
    const cancel = $("#oauthCancelBtn");
    if (cancel) cancel.addEventListener("click", () => { OAUTH.stop(); setOauthStatus("Cancelled.", false); });

    let busy = false;
    OAUTH.pollTimer = setInterval(async () => {
      if (busy) return;
      if (Date.now() > deadline) {
        OAUTH.stop();
        setOauthStatus("The code expired — try again, or paste a token below.", true);
        return;
      }
      busy = true;
      try {
        const r = await githubPost("https://github.com/login/oauth/access_token", {
          client_id: clientId,
          device_code: dev.device_code,
          grant_type: "urn:ietf:params:oauth:grant-type:device_code",
        });
        const d = r.data || {};
        if (d.access_token) {
          OAUTH.stop();
          token.set(d.access_token);
          closeConnect();
          void syncConnectUi().then(() => {
            toast(`Connected as @${(state.user && state.user.login) || "GitHub"}`);
            if (state.pendingStart) { const run = state.pendingStart; state.pendingStart = null; run(); }
          });
          return;
        }
        const err = d.error || "";
        if (err === "authorization_pending" || err === "slow_down") {
          const wait = $(".oauth-wait");
          if (wait) wait.textContent = "waiting for approval…";
          return;
        }
        OAUTH.stop();
        const friendly = err === "expired_token" ? "The code expired"
          : err === "access_denied" ? "Authorization denied on GitHub"
          : err ? `GitHub said: ${esc(err)}` : `unexpected response (HTTP ${r.status})`;
        setOauthStatus(`${friendly} — try again or paste a token below.`, true);
      } catch (error) {
        OAUTH.stop();
        setOauthStatus(
          `Polling blocked · ${esc(error.message)} — paste a token below to connect.`, true);
      } finally {
        busy = false;
      }
    }, interval);
  }

  async function gh(method, path, body) {
    const t = token.get();
    if (!t) throw new Error("Connect GitHub first.");
    const res = await fetch(API + path, {
      method,
      headers: {
        Authorization: `Bearer ${t}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(45_000), // hung API → failure UX, not a spinner
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const data = await res.json();
        if (data.message) detail += ` — ${data.message}`;
      } catch (_) { /* noop */ }
      if (res.status === 401) { token.clear(); syncConnectUi(); }
      throw new Error(detail);
    }
    if (path === "/user" || path.startsWith("/user?")) {
      state.scopes = res.headers.get("x-oauth-scopes") || "";
    }
    return res.status === 204 ? null : res.json();
  }

  // ---------- connect UI --------------------------------------------------
  const connectBtn = $("#connectBtn");
  const connectModal = $("#connectModal");

  let connectReturnFocus = null;
  function openConnect() {
    connectReturnFocus = document.activeElement;
    const account = $("#connectAccount");
    const input = $("#patInput");
    if (token.get() && state.user) {
      account.hidden = false;
      const scopeText = state.scopes
        ? `token scopes · ${state.scopes}`
        : "fine-grained token";
      account.innerHTML = `<span class="user-avatar">${esc((state.user.login || "?").slice(0, 2).toUpperCase())}</span>
        <span><strong>@${esc(state.user.login)}</strong><small>Connected · ${esc(state.user.name || "GitHub")}</small>
        <small class="token-scopes" title="What this token may do">${esc(scopeText)}</small></span>
        <button type="button" class="btn-link danger" id="patDisconnect">Disconnect</button>`;
      connectBtn.title = `Connected as @${state.user.login} · ${scopeText}`;
      $("#patDisconnect").addEventListener("click", () => {
        token.clear();
        state.user = null;
        syncConnectUi();
        closeConnect();
        toast("GitHub disconnected");
      });
    } else {
      account.hidden = true;
      account.innerHTML = "";
    }
    input.value = "";
    connectModal.hidden = false;
    document.body.style.overflow = "hidden";
    window.setTimeout(() => input.focus(), 50);
  }

  function closeConnect() {
    OAUTH.stop();
    connectModal.hidden = true;
    if ($("#newReviewModal") && $("#newReviewModal").hidden) document.body.style.overflow = "";
    if (connectReturnFocus && document.contains(connectReturnFocus)) {
      connectReturnFocus.focus();
      connectReturnFocus = null;
    }
  }

  async function syncConnectUi() {
    if (!connectBtn) return;
    try {
      if (!token.get()) {
        state.user = null;
        connectBtn.classList.remove("connected");
        connectBtn.innerHTML = `<i></i><span>Connect GitHub</span>`;
        return;
      }
      try {
        const user = await gh("GET", "/user");
        state.user = user;
        connectBtn.classList.add("connected");
        connectBtn.innerHTML = `<i></i><span>@${esc(user.login)}</span>`;
      } catch (_) {
        state.user = null;
        connectBtn.classList.remove("connected");
        connectBtn.innerHTML = `<i></i><span>Connect GitHub</span>`;
      }
    } finally {
      document.dispatchEvent(new CustomEvent("proof:auth"));
    }
  }

  async function connect() {
    const input = $("#patInput");
    const value = input.value.trim();
    if (!value) { toast("Paste a token first", "error"); return; }
    const button = $("#patConnectBtn");
    button.disabled = true;
    button.textContent = "Verifying…";
    const previous = token.get();
    token.set(value);
    try {
      const user = await gh("GET", "/user");
      state.user = user;
      syncConnectUi();
      closeConnect();
      toast(`Connected as @${user.login}`);
      if (state.pendingStart) { const run = state.pendingStart; state.pendingStart = null; run(); }
    } catch (error) {
      token.set(previous);
      toast(`Connection failed · ${error.message}`, "error");
    } finally {
      button.disabled = false;
      button.textContent = "Connect";
    }
  }

  // ---------- run flow ----------------------------------------------------
  const reviewModal = $("#newReviewModal");
  const reviewForm = $("#reviewForm");
  const runProgress = $("#runProgress");
  const liveResult = $("#liveResult");

  function showPhase(phase) {
    reviewForm.hidden = phase !== "form";
    runProgress.hidden = phase !== "run";
    liveResult.hidden = phase !== "result";
    reviewModal.classList.toggle("wide", phase === "result");
  }

  function setSteps(items) {
    const list = $(".run-progress ul", runProgress);
    list.innerHTML = items
      .map((item) => `<li class="${item.state || ""}">${esc(item.label)}${item.hint ? ` <small>${esc(item.hint)}</small>` : ""}</li>`)
      .join("");
  }

  function setProgress(text, pct) {
    $("#progressCopy").textContent = text;
    $("#progressBar").style.width = `${pct}%`;
  }

  function parsePrUrl(value) {
    const match = String(value).trim().match(/^https?:\/\/(?:www\.)?github\.com\/([^/\s]+)\/([^/\s]+)\/pull\/(\d+)/i);
    if (!match) return null;
    return { owner: match[1], repo: match[2].replace(/\.git$/i, ""), pr: Number(match[3]) };
  }

  // ---------- topbar run chip (background runs stay visible) ------------
  function setRunChip(mode, text) {
    const chip = $("#runChip");
    state.chipMode = mode;
    if (!chip) return;
    if (!mode) { chip.hidden = true; chip.className = "run-chip"; chip.innerHTML = ""; return; }
    chip.hidden = false;
    chip.className = `run-chip ${mode}`;
    chip.innerHTML = mode === "running"
      ? `<i class="chip-spin"></i><span>${esc(text)}</span>`
      : `<i class="chip-dot"></i><span>${esc(text)}</span>`;
  }

  function openExistingResult() {
    if (!state.review) return;
    reviewModal.hidden = false;
    document.body.style.overflow = "hidden";
    renderResult();
    showPhase("result");
    setRunChip(null);
  }

  function openRunProgress() {
    reviewModal.hidden = false;
    document.body.style.overflow = "hidden";
    showPhase("run");
    setRunChip(null);
  }

  // ---------- open-PR picker under the URL field ------------------------
  async function refreshPrPicker() {
    const picker = $("#prPicker");
    const input = $("#prUrl");
    if (!picker || !input) return;
    const target = parsePrUrl(input.value);
    if (!target || !token.get()) { picker.hidden = true; return; }
    const slug = `${target.owner}/${target.repo}`;
    if (!prPickerCache[slug]) {
      try {
        const pulls = await gh("GET", `/repos/${slug}/pulls?state=open&per_page=6`);
        prPickerCache[slug] = (Array.isArray(pulls) ? pulls : []).filter((pr) => !pr.draft).slice(0, 5);
      } catch (_) { prPickerCache[slug] = []; }
    }
    const list = prPickerCache[slug];
    if (!list.length) { picker.hidden = true; return; }
    picker.hidden = false;
    picker.innerHTML = `<span class="pr-picker-label">Open PRs · ${esc(slug)}</span>` +
      list.map((pr) => `<button type="button" class="pr-chip" data-pr="${pr.number}"><b>#${pr.number}</b> ${esc(String(pr.title || "").slice(0, 60))}</button>`).join("");
    $$(".pr-chip", picker).forEach((btn) => btn.addEventListener("click", () => {
      input.value = `https://github.com/${slug}/pull/${btn.dataset.pr}`;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      void refreshPrPicker();
    }));
  }

  // ---------- verdict history (localStorage, this browser) ---------------
  function getDecisions() {
    try { return JSON.parse(localStorage.getItem(DECISIONS_KEY) || "[]"); } catch (_) { return []; }
  }

  function recordDecision(record) {
    const list = [record, ...getDecisions().filter((d) => !(d.slug === record.slug && d.pr === record.pr && d.at === record.at))].slice(0, 20);
    try { localStorage.setItem(DECISIONS_KEY, JSON.stringify(list)); } catch (_) { /* noop */ }
    renderDecisions();
  }

  function renderDecisions() {
    const box = $("#verdictHistory");
    if (!box) return;
    const list = getDecisions();
    if (!list.length) { box.hidden = true; box.innerHTML = ""; return; }
    box.hidden = false;
    box.innerHTML = `<h4>Your verdicts <span class="live-count">posted from this browser</span></h4><ul>` +
      list.slice(0, 5).map((d) => `<li>
        <a href="${esc(d.url || `https://github.com/${d.slug}/pull/${d.pr}`)}" target="_blank" rel="noopener">
          <b>${esc(String(d.event || "").replace("_", " ").toLowerCase())}</b> ${esc(d.slug)}#${d.pr}</a>
        <small>${esc(d.at ? new Date(d.at).toLocaleString() : "")}</small>
      </li>`).join("") + `</ul>`;
  }

  // ---------- exports ----------------------------------------------------
  function exportMarkdown() {
    if (!state.review || !state.review.comment) { toast("No review to export yet", "error"); return; }
    navigator.clipboard.writeText(state.review.comment.body)
      .then(() => toast("Review Markdown copied to clipboard"))
      .catch(() => toast("Copy failed — your browser blocked clipboard access", "error"));
  }

  function exportJson() {
    if (!state.review) { toast("No review to export yet", "error"); return; }
    const { parsed, run, slug, pr, comment } = state.review;
    const packet = {
      product: "PixelProof",
      slug, pr,
      run: { id: run.id, number: run.run_number, url: run.html_url, conclusion: run.conclusion },
      review: {
        url: comment.url, author: comment.user, verdict: parsed.label, summary: parsed.summary,
        issues: parsed.issues, metrics: parsed.metrics, tests: parsed.tests,
        pairs: parsed.pairs.map((pair) => ({ caption: pair.caption, stats: pair.stats, base: pair.base, head: pair.head })),
      },
      exportedAt: new Date().toISOString(),
    };
    const blob = new Blob([JSON.stringify(packet, null, 2)], { type: "application/json" });
    const anchor = document.createElement("a");
    anchor.href = URL.createObjectURL(blob);
    anchor.download = `pixelproof-${slug.replace("/", "-")}-pr${pr}.json`;
    anchor.click();
    URL.revokeObjectURL(anchor.href);
    toast("Evidence packet downloaded");
  }

  function stopPolling() {
    if (state.poll) { window.clearInterval(state.poll); state.poll = null; }
  }

  function stopSetupPoll() {
    if (state.setupPoll) { window.clearInterval(state.setupPoll); state.setupPoll = null; }
  }

  // Retry card for failures that happen *after* a run has finished
  // (timeout, review fetch) — the run itself isn't the problem.
  function insertRetryCard({ title, lines, logUrl, prUrl }) {
    const copy = $("#progressCopy");
    if (!copy) return;
    copy.insertAdjacentHTML("afterend", `
      <div class="fix-card">
        <h4>${esc(title)}</h4>
        <ul>${lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>
        <div class="fix-actions">
          ${logUrl ? `<a class="btn secondary" href="${esc(logUrl)}" target="_blank" rel="noopener">Open Actions log ↗</a>` : ""}
          ${prUrl ? `<a class="btn secondary" href="${esc(prUrl)}" target="_blank" rel="noopener">Open PR ↗</a>` : ""}
          <button class="btn primary" id="retryRunBtn">Re-run review</button>
        </div>
      </div>`);
    const btn = $("#retryRunBtn");
    if (btn) btn.addEventListener("click", () => startFromUrl());
  }

  function startFromUrl() {
    const target = parsePrUrl($("#prUrl").value);
    if (!target) { toast("Enter a pull request URL like https://github.com/owner/repo/pull/12", "error"); return; }
    if (!token.get()) {
      state.pendingStart = startFromUrl;
      openConnect();
      return;
    }
    // A newer submission supersedes any in-flight one: runReview checks
    // its sequence after every await, so a stale call never dispatches.
    const seq = ++state.startSeq;
    stopPolling();
    stopSetupPoll();
    setRunChip(null);
    state.run = null;
    state.review = null;
    state.pollErrors = 0;
    state.lastFailedStep = "";
    // drop any cards left by a previous run in this session
    $$(".setup-wizard, .fix-card", runProgress).forEach((node) => node.remove());
    // open the modal if this started from Re-run / pending-after-connect
    reviewModal.hidden = false;
    document.body.style.overflow = "hidden";
    showPhase("run");
    setSteps([{ label: "Connecting to GitHub", state: "active" }]);
    setProgress("Checking the PixelProof workflow on this repository…", 12);
    void runReview(target, seq);
  }

  async function runReview(target, seq) {
    const { owner, repo, pr } = target;
    const slug = `${owner}/${repo}`;
    const stale = () => seq !== state.startSeq;
    try {
      const repoMeta = await gh("GET", `/repos/${slug}`);
      if (stale()) return;
      state.repoMeta = repoMeta;
      // Validate the PR itself before dispatching a doomed run.
      let prMeta = null;
      try {
        prMeta = await gh("GET", `/repos/${slug}/pulls/${pr}`);
      } catch (prError) {
        if (stale()) return;
        if (/HTTP 404/.test(prError.message)) {
          setSteps([{ label: `PR #${pr} not found in ${slug}`, state: "error" }]);
          setProgress(`No pull request #${pr} exists in ${slug} — check the number and try again.`, 100);
          toast(`PR #${pr} not found in ${slug}`, "error");
          return;
        }
        throw prError;
      }
      if (stale()) return;
      const closed = !!(prMeta && prMeta.state !== "open");
      setSteps([
        { label: `Repository ${slug}`, state: "done" },
        { label: `PR #${pr}${closed ? " (closed)" : ""}`, state: "done", hint: closed ? "reviewing a closed PR" : "" },
        { label: "Locating PixelProof workflow", state: "active" },
      ]);
      setProgress(`Default branch ${repoMeta.default_branch} · looking for the workflow…`, 24);

      const workflows = await gh("GET", `/repos/${slug}/actions/workflows`);
      if (stale()) return;
      const workflow = (workflows.workflows || []).find(
        (wf) => wf.state === "active" && /pixelproof/i.test(`${wf.path} ${wf.name}`)
      );
      if (!workflow) {
        setSteps([
          { label: `Repository ${slug}`, state: "done" },
          { label: "PixelProof workflow not installed", state: "error" },
        ]);
        setProgress("This repository isn't set up yet — install the workflow and secrets below, then re-check.", 100);
        renderSetupWizard(slug, repoMeta);
        return;
      }

      setSteps([
        { label: `Repository ${slug}`, state: "done" },
        { label: `Workflow ${workflow.name}`, state: "done" },
        { label: `Dispatching review of PR #${pr}`, state: "active" },
      ]);
      setProgress(`Queueing a live pipeline run for ${slug}#${pr}…`, 38);
      if (stale()) return;
      const dispatchedAt = Date.now();
      try {
        await gh("POST", `/repos/${slug}/actions/workflows/${workflow.id}/dispatches`, {
          ref: repoMeta.default_branch,
          inputs: { pr: String(pr) },
        });
      } catch (dispatchError) {
        if (stale()) return;
        // An installed workflow from before manual dispatch existed has
        // no workflow_dispatch trigger — offer an upgrade, not a dead end.
        if (/HTTP 422/.test(dispatchError.message) && /workflow_dispatch/.test(dispatchError.message)) {
          setSteps([
            { label: `Repository ${slug}`, state: "done" },
            { label: `Workflow ${workflow.name}`, state: "done" },
            { label: "Installed workflow is outdated", state: "error" },
          ]);
          setProgress("This repo's workflow predates manual dispatch — upgrade it to the current version, then re-check.", 100);
          renderSetupWizard(slug, repoMeta, { upgrade: true });
          return;
        }
        throw dispatchError;
      }
      if (stale()) return;

      setSteps([
        { label: `Repository ${slug}`, state: "done" },
        { label: `Workflow ${workflow.name}`, state: "done" },
        { label: `PR #${pr} dispatched`, state: "done" },
        { label: "Waiting for a runner", state: "active" },
      ]);
      setProgress("Run dispatched — waiting for GitHub Actions to pick it up…", 50);
      toast("Live run dispatched to GitHub Actions");
      setRunChip("running", `Reviewing ${slug}#${pr}…`);

      const deadline = Date.now() + 15 * 60 * 1000;
      state.poll = window.setInterval(async () => {
        if (stale()) { stopPolling(); return; }
        try {
          if (Date.now() > deadline) {
            stopPolling();
            setRunChip(null);
            setSteps([{ label: "Timed out waiting for the run", state: "error" }]);
            setProgress("Timed out waiting for the run — open the Actions tab to check.", 100);
            insertRetryCard({
              title: "Still waiting after 15 minutes",
              lines: [
                "The run may be queued behind a busy runner, or it never started.",
                "Check the Actions tab, then re-run — dispatching again is safe.",
              ],
              prUrl: `https://github.com/${slug}/pull/${pr}`,
            });
            toast("Timed out waiting for the run", "error");
            return;
          }
          const runs = await gh("GET", `/repos/${slug}/actions/runs?per_page=15`);
          if (stale()) return;
          state.pollErrors = 0;
          // Newest match wins — never attach to a run from an earlier dispatch.
          const run = (runs.workflow_runs || [])
            .filter((r) =>
              r.path === workflow.path &&
              ["workflow_dispatch", "repository_dispatch"].includes(r.event) &&
              Date.parse(r.created_at) >= dispatchedAt - 20000)
            .sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))[0];
          if (!run) return;
          state.run = run;
          // Progress display is best-effort: a jobs hiccup must not kill the poll.
          try { await renderRunProgress(slug, run); } catch (_) { /* keep polling */ }
          if (run.status === "completed") {
            stopPolling();
            try {
              if (run.conclusion === "success") await loadReview(slug, pr, run);
              else await failRun(slug, run);
            } catch (loadError) {
              // The run finished; only fetching its outcome failed.
              if (stale()) return;
              setRunChip(null);
              setSteps([{ label: "Run finished but the review couldn't be loaded", state: "error" }]);
              setProgress(`Run finished, but reading the review failed · ${loadError.message}`, 100);
              insertRetryCard({
                title: "The run finished but the review didn't load",
                lines: [
                  "The pipeline ran — only fetching the posted review failed (usually a transient API hiccup).",
                  "Re-run to fetch again, or open the PR to see the review directly.",
                ],
                logUrl: run.html_url,
                prUrl: `https://github.com/${slug}/pull/${pr}`,
              });
              toast(`Review fetch failed · ${loadError.message}`, "error");
            }
          }
        } catch (error) {
          if (stale()) return;
          state.pollErrors += 1;
          if (state.pollErrors <= 3 && Date.now() <= deadline) {
            setProgress(`Connection hiccup — retrying (${state.pollErrors}/3) · ${error.message}`, 60);
            return;
          }
          stopPolling();
          setRunChip(null);
          setProgress(`Polling failed · ${error.message}`, 100);
          toast(`Polling failed · ${error.message}`, "error");
        }
      }, 3000);
    } catch (error) {
      if (stale()) return;
      setRunChip(null);
      setSteps([{ label: "Launch failed", state: "error" }]);
      setProgress(error.message, 100);
      toast(error.message, "error");
    }
  }

  async function renderRunProgress(slug, run) {
    const jobs = await gh("GET", `/repos/${slug}/actions/runs/${run.id}/jobs`);
    const job = (jobs.jobs || [])[0];
    if (job && job.steps) {
      const bad = job.steps.find((s) => s.conclusion === "failure");
      if (bad) state.lastFailedStep = bad.name;
    }
    const steps = [];
    if (run.status === "queued") steps.push({ label: "Runner queued", state: "active" });
    if (job) {
      for (const step of job.steps || []) {
        const stepState = step.conclusion === "success" ? "done" : step.conclusion === "failure" ? "error" : "active";
        steps.push({ label: step.name, state: stepState });
      }
    } else {
      steps.push({ label: "Runner assigned — installing PixelProof", state: "active" });
    }
    setSteps(steps);
    const statusText = run.status === "completed" ? `Run ${run.conclusion}` : `Run ${run.status}`;
    setProgress(`${statusText} · ${Math.max(1, Math.round((Date.now() - Date.parse(run.created_at)) / 1000))}s elapsed · run #${run.run_number}`, run.status === "completed" ? 100 : 66);
  }

  const KNOWN_RUN_FIXES = [
    { match: /check secret availability/i, title: "The secret check failed",
      fixes: [
        "NEBIUS_API_KEY is missing or unreadable in this repo — set it under Settings → Secrets and variables → Actions.",
        "Copy fix: gh secret set NEBIUS_API_KEY --repo OWNER/REPO  (paste the key at the prompt)",
        "Fork PRs don't receive repository secrets — re-run manually via Actions → Run workflow against the PR.",
      ] },
    { match: /run pixelproof review/i, title: "The review step failed",
      fixes: [
        "The secret was found (the guard passed), so this is the model call or pipeline itself — not a missing key.",
        "Most often a wrong or expired key value — Nebius returns 401. Re-set NEBIUS_API_KEY under Settings → Secrets and variables → Actions.",
        "Copy fix: gh secret set NEBIUS_API_KEY --repo OWNER/REPO  (paste the key at the prompt)",
        "Nebius outages and network errors are usually transient — hit Re-run.",
        "Otherwise open the Actions log: the failing line is at the bottom of the Run PixelProof review step.",
      ] },
    { match: /install playwright browser/i, title: "Browser install failed",
      fixes: ["Runner network hiccup — hit Re-run.", "If it persists, re-run from the Actions tab (a different runner)."] },
    { match: /install pixelproof from source/i, title: "Package install failed",
      fixes: ["pip/git couldn't fetch the package — hit Re-run.", "Check the install URL in proof.yml is correct."] },
    { match: /set up python/i, title: "Runner setup failed",
      fixes: ["GitHub runner issue — hit Re-run."] },
  ];

  async function failRun(slug, run) {
    setSteps([{ label: `Pipeline ${run.conclusion}`, state: "error" }]);
    setProgress("The run failed — fixes below.", 100);
    if (reviewModal.hidden) {
      setRunChip("failed", `Run failed · view fixes`);
      toast(`Run failed for ${slug} — fix suggestions ready`, "error", { label: "Show fixes", onClick: openRunProgress });
    } else {
      setRunChip(null);
    }
    const copy = $("#progressCopy");
    let failedStep = state.lastFailedStep || "";
    if (!failedStep) {
      try {
        const jobs = await gh("GET", `/repos/${slug}/actions/runs/${run.id}/jobs`);
        const job = (jobs.jobs || [])[0];
        const bad = ((job && job.steps) || []).find((s) => s.conclusion === "failure");
        if (bad) failedStep = bad.name;
      } catch (_) { /* fixes fall back to the generic list */ }
    }
    const known = KNOWN_RUN_FIXES.find((k) => k.match.test(failedStep));
    const title = known ? known.title : "The pipeline failed";
    const fixes = known ? known.fixes : [
      "Open the Actions log — the failing step is highlighted there.",
      "Missing secrets are the most common cause: check Settings → Secrets and variables → Actions.",
      "Transient runner errors clear up with Re-run.",
    ];
    copy.insertAdjacentHTML("afterend", `
      <div class="fix-card">
        <h4>${esc(title)}${failedStep ? ` <small>· ${esc(failedStep)}</small>` : ""}</h4>
        <ul>${fixes.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
        <div class="fix-actions">
          <a class="btn secondary" href="${esc(run.html_url)}" target="_blank" rel="noopener">Open Actions log ↗</a>
          <button class="btn primary" id="fixRerunBtn">Re-run review</button>
        </div>
      </div>`);
    const rerun = $("#fixRerunBtn");
    if (rerun) rerun.addEventListener("click", () => startFromUrl());
    toast("Run failed — fix suggestions shown", "error");
    // Best-effort: pull the failing step's real error line from the
    // Actions log and pin it to the top of the card. Never blocks.
    void enrichFixCardWithLog(slug, run, copy);
  }

  // Fetch the failing job's log and append its last error-ish line.
  // Any failure (no token, CORS, empty log) leaves the card as-is.
  async function enrichFixCardWithLog(slug, run, copy) {
    try {
      if (!token.get()) return;
      const jobs = await gh("GET", `/repos/${slug}/actions/runs/${run.id}/jobs`);
      const job = (jobs.jobs || []).find((j) => j.conclusion === "failure") || (jobs.jobs || [])[0];
      if (!job) return;
      const res = await fetch(`https://api.github.com/repos/${slug}/actions/jobs/${job.id}/logs`, {
        headers: { Authorization: `Bearer ${token.get()}` },
        signal: AbortSignal.timeout(30_000),
      });
      if (!res.ok) return;
      const tail = (await res.text()).slice(-200_000);
      const hit = tail.split("\n").reverse().find((line) => {
        const t = line.trim();
        return t.length > 8 && /traceback|error|exception|401|403|429|500|502|503|timeout|connection|runtimeerror|valueerror|keyerror|filenotfound|exit code/i.test(t);
      });
      if (!hit) return;
      const card = copy.nextElementSibling;
      if (!card || !card.classList.contains("fix-card")) return;
      const ul = card.querySelector("ul");
      if (!ul) return;
      const li = document.createElement("li");
      li.className = "log-error";
      li.innerHTML = `<b>From the Actions log:</b> ${esc(hit.trim().slice(0, 240))}`;
      ul.prepend(li);
    } catch (_) { /* card already explains itself */ }
  }

  // ── setup wizard for repos without the workflow ────────────────────
  function renderSetupWizard(slug, repoMeta, opts = {}) {
    const upgrade = !!opts.upgrade;
    const copy = $("#progressCopy");
    if (!copy) return;
    const branch = (repoMeta && repoMeta.default_branch) || "main";
    const secretsPage = `https://github.com/${slug}/settings/secrets/actions`;
    copy.insertAdjacentHTML("afterend", `
      <div class="setup-wizard" id="setupWizard">
        <h4>${upgrade ? "Upgrade" : "Set up"} PixelProof in <code>${esc(slug)}</code></h4>
        <div class="setup-auto">
          <p><strong>One click, then walk away.</strong> Installs the workflow (opens an install PR only if branch rules require one), waits for it to land, and starts your review automatically. Only a missing <code>NEBIUS_API_KEY</code> needs you — secrets can't be set from a browser.</p>
          <button class="btn primary" id="wfAutoStartBtn"><svg><use href="#i-spark"/></svg>Install &amp; auto-start</button>
        </div>
        <div class="setup-step">
          <b>1</b><div class="setup-body">
            <strong>${upgrade ? "Upgrade" : "Install"} the workflow file</strong>
            <span class="setup-status" id="wfStatus">${upgrade ? "outdated" : "not installed"}</span>
            <p id="wfInstallDesc">${upgrade
              ? `Replaces <code>.github/workflows/pixelproof.yml</code> on <code>${esc(branch)}</code> with the current version (adds manual dispatch).`
              : `Writes <code>.github/workflows/pixelproof.yml</code> to <code>${esc(branch)}</code> using your token.`}</p>
            <button class="btn primary" id="wfInstallBtn">${upgrade ? "Upgrade workflow file" : "Install workflow file"}</button>
          </div>
        </div>
        <div class="setup-step">
          <b>2</b><div class="setup-body">
            <strong>Add secrets</strong>
            <span class="setup-status" id="secStatus">checking…</span>
            <ul class="setup-secrets" id="setupSecrets"><li>Loading secret status…</li></ul>
          </div>
        </div>
        <div class="setup-step">
          <b>3</b><div class="setup-body">
            <strong>Re-check & start</strong>
            <p>Verifies the workflow (and the required secret, when visible) before dispatching a real run.</p>
            <button class="btn primary" id="setupRecheckBtn">Re-check & start review</button>
          </div>
        </div>
        <p class="setup-note">Installing needs a token with <em>Contents: write</em> (plus <em>Pull requests: write</em> when your repo requires PRs); secrets need <em>admin</em>.
          <a href="${esc(secretsPage)}" target="_blank" rel="noopener">Open secrets page ↗</a></p>
      </div>`);

    const installBtn = $("#wfInstallBtn");
    let installing = false;
    const findInstallPr = (prs) => (Array.isArray(prs) ? prs : []).find(
      (pr) => pr.head && typeof pr.head.ref === "string" && pr.head.ref.startsWith("pixelproof-install"));

    const showPr = (pr) => {
      const status = $("#wfStatus");
      if (status) {
        status.textContent = `PR #${pr.number} opened ✓`;
        status.classList.add("ok");
        status.classList.remove("bad");
      }
      const desc = $("#wfInstallDesc");
      if (desc) desc.innerHTML = `Opened install PR #${pr.number} — merge it to activate reviews.`;
      let link = $("#wfPrLink");
      if (!link) {
        link = document.createElement("a");
        link.id = "wfPrLink";
        link.className = "btn secondary";
        link.target = "_blank";
        link.rel = "noopener";
        installBtn.insertAdjacentElement("afterend", link);
      }
      link.href = pr.html_url;
      link.textContent = `Open PR #${pr.number} ↗`;
      // From here the button only *checks* — it never creates another PR.
      installBtn.dataset.mode = "check";
      installBtn.disabled = false;
      installBtn.textContent = "Check install PR";
      toast(`Your repo rules require a PR — opened #${pr.number}. Merge it, then re-check.`, null, {
        label: `Open PR #${pr.number} ↗`,
        onClick: () => window.open(pr.html_url, "_blank", "noopener"),
      });
      void refreshSecrets(slug, secretsPage);
      void waitForWorkflow(); // merge the PR → review starts itself
    };

    // Read-only: report the existing install PR (or a landed workflow).
    // Never writes, never creates a branch or PR.
    async function checkInstall() {
      if (!token.get()) { openConnect(); return; }
      installBtn.disabled = true;
      installBtn.textContent = "Checking…";
      try {
        const workflows = await gh("GET", `/repos/${slug}/actions/workflows`);
        const wf = (workflows.workflows || []).find((w) => w.state === "active" && /pixelproof/i.test(`${w.path} ${w.name}`));
        if (wf) {
          const status = $("#wfStatus");
          if (status) { status.textContent = "installed ✓"; status.classList.add("ok"); status.classList.remove("bad"); }
          installBtn.dataset.mode = "done";
          installBtn.disabled = true;
          installBtn.textContent = "Installed ✓";
          toast("Workflow is installed — use Re-check & start review");
          return;
        }
        const prs = await gh("GET", `/repos/${slug}/pulls?state=open&per_page=100`);
        const open = findInstallPr(prs);
        if (open) { showPr(open); return; }
        const status = $("#wfStatus");
        if (status) { status.textContent = "no install PR yet"; status.classList.remove("ok"); status.classList.add("bad"); }
        // A closed-without-merge PR: allow a fresh install again.
        installBtn.dataset.mode = "";
        toast("No install PR found — install the workflow file first", "error");
      } catch (error) {
        toast(`Check failed · ${error.message}`, "error");
      } finally {
        if (installBtn.dataset.mode !== "check" && installBtn.dataset.mode !== "done") { installBtn.disabled = false; installBtn.textContent = upgrade ? "Upgrade workflow file" : "Install workflow file"; }
      }
    }

    // Install once. Returns "installed" | "pr"; throws on failure.
    async function doInstall() {
      if (installing) return "busy";
      if (!token.get()) { openConnect(); return "busy"; }
      installing = true;
      installBtn.disabled = true;
      installBtn.textContent = "Installing…";
      try {
        const res = await fetch("https://raw.githubusercontent.com/RANJITHROSAN17/PixelProof/main/.github/workflows/proof.yml", { signal: AbortSignal.timeout(15_000) });
        if (!res.ok) throw new Error(`couldn't fetch proof.yml (${res.status})`);
        // proof.yml carries non-Latin1 text (—, ⏭️, ·); plain btoa() throws on it,
        // and the contents API expects base64 of the UTF-8 bytes anyway.
        const bytes = new TextEncoder().encode(await res.text());
        let bin = "";
        for (let i = 0; i < bytes.length; i += 1) bin += String.fromCharCode(bytes[i]);
        const content = btoa(bin);
        // Overwriting an existing file requires its current sha; a fresh
        // install (404) needs none. Fetch it once — the same sha is valid
        // on the branch-rule fallback branch, cut from the same base ref.
        let fileSha;
        try {
          const existing = await gh("GET", `/repos/${slug}/contents/.github/workflows/pixelproof.yml`);
          fileSha = existing && existing.sha;
        } catch (err) {
          if (!/HTTP 404/.test(String(err && err.message))) throw err;
        }
        const putWorkflow = (targetBranch) => gh("PUT", `/repos/${slug}/contents/.github/workflows/pixelproof.yml`, {
          message: upgrade ? "Upgrade PixelProof review workflow" : "Install PixelProof review workflow",
          content,
          branch: targetBranch,
          ...(fileSha ? { sha: fileSha } : {}),
        });
        try {
          await putWorkflow(branch);
        } catch (err) {
          if (!String(err && err.message).includes("HTTP 409")) throw err;
          // Branch rules forbid direct pushes → commit to a branch and open a PR.
          // Reuse an existing install PR if one is already open — never duplicate.
          // If the listing itself fails, abort rather than risk a duplicate PR.
          let open = null;
          try {
            const prs = await gh("GET", `/repos/${slug}/pulls?state=open&per_page=100`);
            open = findInstallPr(prs);
          } catch (listErr) {
            throw new Error(`couldn't list open PRs (${listErr.message}) — retry to avoid duplicate install PRs`);
          }
          if (open) { showPr(open); return "pr"; }
          const ref = await gh("GET", `/repos/${slug}/git/ref/heads/${branch}`);
          const sha = ref && ref.object && ref.object.sha;
          if (!sha) throw new Error("couldn't read the base branch ref");
          const head = `pixelproof-install-${Date.now().toString(36)}`;
          try {
            await gh("POST", `/repos/${slug}/git/refs`, { ref: `refs/heads/${head}`, sha });
          } catch (refErr) {
            if (!String(refErr && refErr.message).includes("already exists")) throw refErr;
          }
          await putWorkflow(head);
          const pr = await gh("POST", `/repos/${slug}/pulls`, {
            title: "Install PixelProof review workflow",
            head,
            base: branch,
            body: "Adds `.github/workflows/pixelproof.yml` (installed by PixelProof setup). Merge this PR to activate evidence-grounded reviews.",
          });
          showPr(pr);
          return "pr";
        }
        const status = $("#wfStatus");
        if (status) { status.textContent = "installed ✓"; status.classList.add("ok"); status.classList.remove("bad"); }
        installBtn.disabled = true;
        installBtn.textContent = upgrade ? "Upgraded ✓" : "Installed ✓";
        toast(upgrade ? "Workflow upgraded" : "Workflow file installed");
        void refreshSecrets(slug, secretsPage);
        return "installed";
      } catch (error) {
        installBtn.disabled = false;
        installBtn.dataset.mode = "";
        installBtn.textContent = upgrade ? "Upgrade workflow file" : "Install workflow file";
        const status = $("#wfStatus");
        if (status) { status.textContent = "failed"; status.classList.add("bad"); }
        toast(`Install failed · ${error.message}`, "error");
        return "failed";
      } finally {
        installing = false;
      }
    }

    // Poll for the workflow to land (merge the install PR), then dispatch
    // automatically. The one thing the browser cannot do — setting
    // NEBIUS_API_KEY — pauses here with a clear pointer instead.
    async function workflowReady() {
      const workflows = await gh("GET", `/repos/${slug}/actions/workflows`);
      const wf = (workflows.workflows || []).find((w) => w.state === "active" && /pixelproof/i.test(`${w.path} ${w.name}`));
      if (!wf) return false;
      let names = null;
      try {
        const sec = await gh("GET", `/repos/${slug}/actions/secrets`);
        names = (sec.secrets || []).map((s) => s.name);
      } catch (_) { /* no admin — can't verify; the run's guard covers it */ }
      if (names && !names.includes("NEBIUS_API_KEY")) return "needs-secret";
      return true;
    }
    function waitForWorkflow() {
      if (state.setupPoll) return;
      const status = $("#wfStatus");
      if (status && !/PR #\d+/.test(status.textContent)) status.textContent = "waiting for install…";
      let tries = 0;
      const check = async () => {
        tries += 1;
        try {
          const ready = await workflowReady();
          if (ready === "needs-secret") {
            stopSetupPoll();
            const sec = $("#secStatus");
            if (sec) { sec.textContent = "NEBIUS_API_KEY missing"; sec.classList.add("bad"); }
            toast("Set NEBIUS_API_KEY (step 2), then Re-check & start review", "error");
            return;
          }
          if (ready) { stopSetupPoll(); startFromUrl(); return; }
          // Keep "PR #N opened ✓" visible while waiting — don't replace it.
          if (status && !/PR #\d+/.test(status.textContent)) status.textContent = `waiting for install… (${tries * 8}s)`;
          if (tries >= 45) { stopSetupPoll(); toast("Still waiting — merge the install PR, then Re-check & start review", "error"); }
        } catch (_) { /* transient — keep polling */ }
      };
      void check(); // check right away — don't make the user wait a full interval
      state.setupPoll = window.setInterval(check, 8000);
    }

    if (installBtn) installBtn.addEventListener("click", () => {
      if (installBtn.dataset.mode === "check") void checkInstall();
      else void doInstall();
    });
    const autoStartBtn = $("#wfAutoStartBtn");
    if (autoStartBtn) autoStartBtn.addEventListener("click", async () => {
      if (!token.get()) { openConnect(); return; }
      autoStartBtn.disabled = true;
      autoStartBtn.textContent = "Installing…";
      const outcome = await doInstall();
      if (outcome === "installed" || outcome === "pr") {
        autoStartBtn.textContent = "Waiting for install…";
        stopSetupPoll(); // reset so waitForWorkflow checks right away
        waitForWorkflow();
      } else {
        // "failed" or "busy" (a manual install is already in flight)
        autoStartBtn.disabled = false;
        autoStartBtn.textContent = "Install & auto-start";
      }
    });

    void refreshSecrets(slug, secretsPage);

    const recheck = $("#setupRecheckBtn");
    if (recheck) recheck.addEventListener("click", async () => {
      recheck.disabled = true;
      recheck.textContent = "Re-checking…";
      try {
        const workflows = await gh("GET", `/repos/${slug}/actions/workflows`);
        const wf = (workflows.workflows || []).find(
          (w) => w.state === "active" && /pixelproof/i.test(`${w.path} ${w.name}`)
        );
        if (!wf) {
          toast($("#wfPrLink") ? "Merge the install PR first, then re-check" : "Workflow still missing — complete step 1", "error");
          recheck.disabled = false;
          recheck.textContent = "Re-check & start review";
          return;
        }
        let names = null;
        try {
          const sec = await gh("GET", `/repos/${slug}/actions/secrets`);
          names = (sec.secrets || []).map((s) => s.name);
        } catch (_) { /* no admin — can't verify; the run's guard covers it */ }
        if (names && !names.includes("NEBIUS_API_KEY")) {
          toast("Set NEBIUS_API_KEY first (step 2)", "error");
          recheck.disabled = false;
          recheck.textContent = "Re-check & start review";
          return;
        }
        startFromUrl();
      } catch (error) {
        toast(`Re-check failed · ${error.message}`, "error");
        recheck.disabled = false;
        recheck.textContent = "Re-check & start review";
      }
    });
  }

  async function refreshSecrets(slug, secretsPage) {
    const list = $("#setupSecrets");
    const status = $("#secStatus");
    if (!list) return;
    const required = ["NEBIUS_API_KEY"];
    const optional = ["TAVILY_API_KEY", "COMPOSIO_API_KEY"];
    let names = null;
    try {
      const sec = await gh("GET", `/repos/${slug}/actions/secrets`);
      names = (sec.secrets || []).map((s) => s.name);
    } catch (_) { names = null; }
    if (!names) {
      if (status) { status.textContent = "can't read (needs admin)"; status.classList.add("bad"); }
      list.innerHTML = `<li>Set <code>NEBIUS_API_KEY</code> (required), optionally
        <code>TAVILY_API_KEY</code> and <code>COMPOSIO_API_KEY</code> —
        <a href="${esc(secretsPage)}" target="_blank" rel="noopener">open the secrets page ↗</a></li>`;
      return;
    }
    const all = [...required, ...optional];
    const missing = all.filter((n) => !names.includes(n));
    if (status) {
      status.textContent = missing.length ? `${missing.length} missing` : "all set ✓";
      status.classList.toggle("ok", !missing.length);
      status.classList.toggle("bad", !!missing.length);
    }
    list.innerHTML = all.map((n) => {
      const req = required.includes(n);
      const has = names.includes(n);
      return `<li class="${has ? "ok" : "bad"}">
        <span>${has ? "✓" : "✗"} <code>${esc(n)}</code>${req ? " · required" : " · optional"}</span>
        ${has ? "" : `<button class="btn secondary" data-ghsecret="${esc(n)}">Copy gh command</button>`}
      </li>`;
    }).join("");
    $$("[data-ghsecret]", list).forEach((btn) =>
      btn.addEventListener("click", async () => {
        const cmd = `gh secret set ${btn.dataset.ghsecret} --repo ${slug}`;
        try { await navigator.clipboard.writeText(cmd); toast(`Copied: ${cmd}`); }
        catch (_) { toast(cmd); }
      })
    );
  }

  async function loadReview(slug, pr, run) {
    setSteps([
      { label: "Pipeline succeeded", state: "done" },
      { label: "Fetching the posted review", state: "active" },
    ]);
    setProgress("Pipeline green — reading the review from the PR…", 92);
    const settled = await Promise.allSettled([
      gh("GET", `/repos/${slug}/issues/${pr}/comments?per_page=100`),
      gh("GET", `/repos/${slug}/pulls/${pr}/reviews?per_page=100`),
    ]);
    if (settled.every((entry) => entry.status === "rejected")) {
      throw new Error((settled[0].reason && settled[0].reason.message) || "couldn't fetch PR comments");
    }
    const comments = settled[0].status === "fulfilled" ? settled[0].value : [];
    const reviews = settled[1].status === "fulfilled" ? settled[1].value : [];
    const since = Date.parse(run.created_at) - 120000;
    const candidates = [
      ...(comments || []).map((c) => ({ body: c.body, at: c.created_at, url: c.html_url, user: (c.user || {}).login || "" })),
      ...(reviews || []).map((r) => ({ body: r.body, at: r.submitted_at, url: r.html_url, user: (r.user || {}).login || "", state: r.state })),
    ]
      .filter((c) => c.body && /pixelproof|pixel change|proof requests|proof ·/i.test(c.body))
      .filter((c) => !c.at || Date.parse(c.at) >= since)
      .sort((a, b) => (Date.parse(b.at || 0) - Date.parse(a.at || 0))
        || ((a.user.includes("bot") ? 0 : 1) - (b.user.includes("bot") ? 0 : 1)));
    const comment = candidates.find((c) => c.user === "github-actions[bot]") || candidates[0];
    if (!comment) {
      setSteps([{ label: "Run succeeded but no review was found on the PR", state: "error" }]);
      setProgress("The pipeline ran, but no bot review appeared on the PR.", 100);
      $("#progressCopy").insertAdjacentHTML("afterend", `
        <div class="fix-card">
          <h4>Likely causes & fixes</h4>
          <ul>
            <li>The bot lacks permission to post — fork PRs get a read-only GITHUB_TOKEN. Fix: run this workflow manually (<em>Actions → Run workflow</em>) against the PR.</li>
            <li>The review posted on a different PR — open the run log and check the PR number it reviewed.</li>
            <li>GitHub may still be rendering the review — wait a few seconds and re-open the PR.</li>
          </ul>
          <div class="fix-actions">
            <a class="btn secondary" href="${esc(run.html_url)}" target="_blank" rel="noopener">Open Actions log ↗</a>
          </div>
        </div>`);
      toast("No review found — fixes shown", "error");
      return;
    }
    state.review = { comment, run, slug, pr, parsed: parseReview(comment.body) };
    void syncProofStatus();
    if (reviewModal.hidden) {
      // run finished in the background — chip + toast, no forced modal
      setRunChip("ready", `Review ready · ${slug}#${pr}`);
      toast(`Live review ready for ${slug}#${pr}`, "ok", { label: "View results", onClick: openExistingResult });
    } else {
      setRunChip(null);
      reviewModal.hidden = false;
      document.body.style.overflow = "hidden";
    }
    const chip = $("#modeChip");
    if (chip) { chip.textContent = `LIVE · ${slug}#${pr}`; chip.classList.add("live"); }
    // re-render the MAIN workspace behind the modal with this real live context
    try {
      const [prMeta, jobsData] = await Promise.all([
        gh("GET", `/repos/${slug}/pulls/${pr}`),
        gh("GET", `/repos/${slug}/actions/runs/${run.id}/jobs`).catch(() => ({ jobs: [] })),
      ]);
      if (window.__proofWorkspace) {
        window.__proofWorkspace.render({
          source: "live",
          fetchedAt: new Date().toISOString(),
          origin: `api.github.com · ${slug}`,
          repo: state.repoMeta || { full_name: slug },
          prs: [], openCount: null, runs: [], runsTotal: null,
          review: {
            slug, pr,
            prMeta: {
              number: prMeta.number, state: prMeta.state, title: prMeta.title,
              user: (prMeta.user || {}).login || "", head: prMeta.head.ref, base: prMeta.base.ref,
              html_url: prMeta.html_url, updated_at: prMeta.updated_at, merged: !!prMeta.merged_at,
            },
            comment, run,
            jobs: jobsData.jobs || [],
            files: null,
            parsed: parseReview(comment.body),
          },
        });
      }
    } catch (error) {
      console.warn("workspace re-render failed:", error);
    }
    try {
      localStorage.setItem("pixelproof.lastReview", JSON.stringify({
        url: `https://github.com/${slug}/pull/${pr}`,
        executor: "GitHub Actions (live)",
        completedAt: new Date().toISOString(),
      }));
    } catch (_) { /* noop */ }
    renderResult();
    showPhase("result");
    toast("Live review received");
  }

  // ---------- markdown parser --------------------------------------------
  function sectionBy(md, headerRe) {
    const match = headerRe.exec(md);
    if (!match) return "";
    const rest = md.slice(match.index + match[0].length);
    const end = rest.search(/\n#### |\n### /);
    return (end < 0 ? rest : rest.slice(0, end)).trim();
  }

  // Live pipeline statistics straight from the Actions runs API. Public
  // repos read fine without a token (a connected PAT raises the budget).
  // Throws on any failure so callers can fall back to the committed
  // snapshot — never invent numbers.
  async function fetchRunStats() {
    const slug = (window.__proofData && window.__proofData.DEFAULT_REPO)
      || "RANJITHROSAN17/pixelproof-demo-app";
    const t = token.get();
    const headers = {
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
    };
    if (t) headers.Authorization = `Bearer ${t}`;
    const res = await fetch(
      `${API}/repos/${slug}/actions/workflows/pixelproof.yml/runs?per_page=30`,
      { headers, signal: AbortSignal.timeout(15_000) },
    );
    if (!res.ok) throw new Error(`workflow runs HTTP ${res.status}`);
    const data = await res.json();
    const runs = Array.isArray(data.workflow_runs) ? data.workflow_runs : [];
    if (!runs.length && !data.total_count) throw new Error("no run data in response");
    return { runs, runsTotal: data.total_count || runs.length, source: "live" };
  }

  // Merge gate: surface the proof/visual-review commit status when present.
  // Honest states only: shown when posted, "not posted" when the API says so,
  // hidden entirely when we cannot know (no token / rate-limited / offline).
  async function syncProofStatus() {
    const el = document.getElementById("proofStatus");
    if (!el) return;
    const rev = state.review;
    if (!rev || !token.get()) { el.hidden = true; return; }
    try {
      const prData = await gh("GET", `/repos/${rev.slug}/pulls/${rev.pr}`);
      const sha = prData && prData.head && prData.head.sha;
      if (!sha) { el.hidden = true; return; }
      const data = await gh("GET", `/repos/${rev.slug}/commits/${sha}/statuses`);
      const st = ((data && data.statuses) || [])
        .find((s) => s.context === "proof/visual-review");
      el.hidden = false;
      el.style.cursor = "";
      el.onclick = null;
      if (!st) {
        el.className = "src-tag proof-status none";
        el.textContent = "Proof check · not posted";
        el.title = "No proof/visual-review status on this commit yet — run a review to post one.";
        return;
      }
      const ok = st.state === "success";
      el.className = `src-tag proof-status ${ok ? "ok" : "bad"}`;
      el.textContent = `Proof check · ${ok ? "\u2713 pass" : "\u2717 fail"}`;
      el.title = st.description || "proof/visual-review";
      if (st.target_url) {
        el.style.cursor = "pointer";
        el.onclick = () => window.open(st.target_url, "_blank", "noopener");
      }
    } catch (_) {
      el.hidden = true; // rate-limited/offline: honest absence, never a fake state
    }
  }

  function parseReview(md) {
    const verdictMatch = md.match(/^###\s+(.+)$/m);
    const verdictRaw = verdictMatch ? verdictMatch[1].trim() : "Review posted";
    const parts = verdictRaw.split(/\s+/);
    const icon = /^[\p{Extended_Pictographic}\uFE0F\u200D]+$/u.test(parts[0] || "") ? parts.shift() : "";
    const label = parts.join(" ");

    let summary = "";
    if (verdictMatch) {
      const after = md.slice(verdictMatch.index + verdictMatch[0].length);
      summary = (after.split(/\n\s*\n/).map((s) => s.trim())
        .find((s) => s && !/^(#|[-*_!>])/.test(s)) || "").replace(/\s+/g, " ");
    }

    const issues = [];
    for (const line of sectionBy(md, /^####\s+(?:🔴\s+)?Issues\s*$/m).split("\n")) {
      const head = line.match(/^-\s*(\S+)\s+\*\*(.+?)\*\*\s*—\s*(\w+)\s*(?:`([^`]*)`)?/);
      if (head) {
        issues.push({ icon: head[1], title: head[2], severity: (head[3] || "note").toLowerCase(), file: head[4] || "", evidence: "", fix: "" });
        continue;
      }
      const ev = line.match(/^\s+-\s+(?:\*\*)?Evidence(?:\*\*)?:\s*(.+)$/i);
      const fx = line.match(/^\s+-\s+(?:\*\*)?Fix(?:\*\*)?:\s*(.+)$/i);
      if (ev && issues.length) issues[issues.length - 1].evidence = ev[1];
      if (fx && issues.length) issues[issues.length - 1].fix = fx[1];
    }

    const bullets = (text) => text.split("\n").filter((l) => l.startsWith("- "))
      .map((l) => l.slice(2).trim().replace(/\*\*(.+?)\*\*/g, "$1"));
    const visuals = bullets(sectionBy(md, /^####\s+.*👀.*$/m));
    const praise = bullets(sectionBy(md, /^####\s+.*👍.*$/m));
    const tests = sectionBy(md, /^####\s+.*🧪.*$/m)
      .split("\n").filter((l) => !l.startsWith("![")).join(" ").replace(/\s+/g, " ").trim();

    // evidence blocks: caption line + ![base]/![head] pair
    const pairs = [];
    let current = null;
    for (const line of sectionBy(md, /^####\s+.*Evidence screenshots.*$/m).split("\n")) {
      const caption = line.match(/^\*\*(.+?)\*\*\s*(?:—\s*(.+))?$/);
      if (caption) {
        current = { caption: caption[1], stats: caption[2] || "", base: "", head: "" };
        pairs.push(current);
        continue;
      }
      const base = line.match(/^!\[base\]\((https:[^)]+)\)/);
      const head = line.match(/^!\[head\]\((https:[^)]+)\)/);
      if (current && base) current.base = base[1];
      if (current && head) current.head = head[1];
    }
    if (!pairs.length) {
      // older format: loose ![base]/![head] matches
      const images = [...md.matchAll(/!\[(base|head)\]\((https:\/\/[^)\s]+)\)/g)].map((m) => ({ kind: m[1], url: m[2] }));
      const bases = images.filter((i) => i.kind === "base").map((i) => i.url);
      const heads = images.filter((i) => i.kind === "head").map((i) => i.url);
      bases.forEach((base, i) => pairs.push({ caption: "", stats: "", base, head: heads[i] || "" }));
    }

    const costLine = (md.match(/^_(?:PixelProof|Proof)\s·\s(.+?)_\s*$/m) || [])[1]
      || (md.match(/^(?:PixelProof|Proof)\s·\s(.+)$/m) || [])[1] || "";
    const pct = (md.match(/measured pixel change ([\d.]+)%/) || [])[1]
      || ((visuals[0] || "").match(/([\d.]+)%/) || [])[1] || "";
    const tokens = costLine.match(/([\d,]+)\s*in\s*\/\s*([\d,]+)\s*out/);
    const money = costLine.match(/\$([\d.]+)/);
    const secs = costLine.match(/([\d.]+)s\b/);

    return {
      verdictRaw, icon, label, summary, issues, visuals, praise, tests, pairs, costLine,
      metrics: {
        pct: pct ? `${pct}%` : "",
        tokens: tokens ? `${tokens[1]} in / ${tokens[2]} out` : "",
        money: money ? `$${money[1]}` : "",
        secs: secs ? `${secs[1]}s` : "",
      },
    };
  }

  // ---------- result rendering -------------------------------------------
  function verdictClass(label) {
    const text = (label || "").toLowerCase();
    if (/approve|clean|looks good/.test(text)) return "pass";
    if (/block|request/.test(text)) return "fail";
    if (/attention|caution|concern/.test(text)) return "warn";
    return "neutral";
  }

  function renderResult() {
    const { parsed, run, slug, pr, comment } = state.review;
    const cls = verdictClass(parsed.label);
    const issueHtml = parsed.issues.length
      ? `<h4>Issues <span class="live-count">${parsed.issues.length}</span></h4>
         <ul class="live-issues">${parsed.issues
           .map(
             (issue) => `<li>
               <span class="sev ${esc(issue.severity)}">${esc(issue.severity)}</span>
               <div><strong>${esc(issue.title)}</strong>
               ${issue.evidence ? `<small><b>Evidence</b> ${esc(issue.evidence)}</small>` : ""}
               ${issue.fix ? `<small><b>Fix</b> ${esc(issue.fix)}</small>` : ""}</div>
             </li>`
           )
           .join("")}</ul>`
      : "";

    const praiseHtml = parsed.praise.length
      ? `<details class="live-praise"><summary>👍 What's good</summary><ul>${parsed.praise.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></details>`
      : "";

    const shownPairs = parsed.pairs.filter((pair) => pair.base || pair.head);
    const imgsHtml = shownPairs.length
      ? `<h4>Visual evidence <span class="live-count">${shownPairs.length} viewports</span></h4>
         <div class="live-imgs">${shownPairs
           .map(
             (pair, i) => `<figure>
               <figcaption><span>BASE</span><span>HEAD</span></figcaption>
               <div class="pair">
                 ${pair.base ? `<img src="${esc(pair.base)}" alt="Base screenshot" loading="lazy" />` : ""}
                 ${pair.head ? `<img src="${esc(pair.head)}" alt="Head screenshot" loading="lazy" />` : ""}
               </div>
               <div class="pair-stats">${esc(parsed.visuals[i] || parsed.visuals[0] || "")}</div>
             </figure>`
           )
           .join("")}</div>`
      : "";

    const costBits = [];
    if (parsed.metrics.money) costBits.push(parsed.metrics.money);
    if (parsed.metrics.tokens) costBits.push(parsed.metrics.tokens);
    if (parsed.metrics.secs) costBits.push(parsed.metrics.secs);
    costBits.push("nvidia/Nemotron-3.5-Super-VL");
    if (parsed.metrics.pct) costBits.push(`${parsed.metrics.pct} pixels changed`);

    liveResult.innerHTML = `
      <div class="live-verdict ${cls}">
        <svg><use href="#i-${cls === "pass" ? "check" : cls === "neutral" ? "spark" : "shield"}"/></svg>
        <div>
          <strong>${esc(parsed.icon)} ${esc(parsed.label)}</strong>
          <span>Posted by <b>${esc(comment.user || "github-actions[bot]")}</b> ·
            <a href="${esc(comment.url || run.html_url)}" target="_blank" rel="noopener">${comment.state ? `review ${esc(comment.state.toLowerCase())}` : `run #${run.run_number}`}</a> ·
            <a href="https://github.com/${esc(slug)}/pull/${pr}" target="_blank" rel="noopener">${esc(slug)}#${pr}</a> ·
            ${esc(comment.at ? new Date(comment.at).toLocaleString() : "")}</span>
        </div>
      </div>
      ${parsed.summary ? `<p class="live-summary">${esc(parsed.summary)}</p>` : ""}
      ${issueHtml}
      ${imgsHtml}
      ${parsed.tests ? `<h4>Tests</h4><p class="live-tests">${esc(parsed.tests)}</p>` : ""}
      ${praiseHtml}
      <div class="live-cost"><span>COST · RUN</span> ${esc(costBits.join(" · "))} ·
        <a href="${esc(run.html_url)}" target="_blank" rel="noopener">logs ↗</a>
        <span class="session-cost" id="sessionCost"></span></div>
      <div class="live-export">
        <button type="button" class="btn secondary" id="liveCopyMd"><svg><use href="#i-copy"/></svg>Copy Markdown</button>
        <button type="button" class="btn secondary" id="liveDlJson"><svg><use href="#i-expand"/></svg>Download evidence JSON</button>
      </div>
      <div class="live-decision">
        <select id="liveEvent" aria-label="Review decision">
          <option value="APPROVE">✓ Approve</option>
          <option value="REQUEST_CHANGES">✕ Request changes</option>
          <option value="COMMENT">✎ Comment only</option>
        </select>
        <input id="liveNote" type="text" placeholder="Optional note for the author…" maxlength="6000" />
        <button type="button" class="btn primary" id="livePostBtn"><svg><use href="#i-github"/></svg>Post review to GitHub</button>
        <button type="button" class="btn secondary" id="liveAgainBtn">Run again</button>
      </div>
      <p class="live-decision-hint" id="liveHint">Posts a real review on
        <a href="https://github.com/${esc(slug)}/pull/${pr}" target="_blank" rel="noopener">${esc(slug)}#${pr}</a>
        as @${esc((state.user || {}).login || "you")} — visible to everyone.</p>`;

    $("#livePostBtn").addEventListener("click", postDecision);
    $("#liveAgainBtn").addEventListener("click", () => startFromUrl());
    $("#liveCopyMd").addEventListener("click", exportMarkdown);
    $("#liveDlJson").addEventListener("click", exportJson);

    // session spend tracker (once per run id)
    if (!state.sessionRuns.has(run.id)) {
      state.sessionRuns.add(run.id);
      const money = parseFloat(String(parsed.metrics.money || "").replace(/[^0-9.]/g, ""));
      if (!Number.isNaN(money)) state.sessionCost += money;
    }
    const sessionEl = $("#sessionCost");
    if (sessionEl) {
      sessionEl.textContent = ` · SESSION ${state.sessionRuns.size} run${state.sessionRuns.size === 1 ? "" : "s"} · $${state.sessionCost.toFixed(4)}`;
    }
  }

  async function postDecision() {
    if (state.posting) return;
    const button = $("#livePostBtn");
    const event = $("#liveEvent").value;
    const note = $("#liveNote").value.trim();
    const { slug, pr } = state.review;
    const fallback = `PixelProof live review — see the automated review above for evidence, visuals and cost.`;
    state.posting = true;
    button.disabled = true;
    button.textContent = "Posting…";
    try {
      const posted = await gh("POST", `/repos/${slug}/pulls/${pr}/reviews`, {
        event,
        body: note || fallback,
      });
      button.innerHTML = `<svg><use href="#i-check"/></svg>Posted`;
      const at = new Date().toISOString();
      const url = (posted && posted.html_url) || `https://github.com/${slug}/pull/${pr}`;
      recordDecision({ slug, pr, event, note, at, url });
      const hint = $("#liveHint");
      if (hint) {
        hint.innerHTML = `<svg><use href="#i-check"/></svg> <strong>Posted</strong> —
          <a href="${esc(url)}" target="_blank" rel="noopener">view your verdict ↗</a>
          · saved to your verdict history below the evidence tab.`;
      }
      toast(`Review ${event.toLowerCase().replace("_", " ")} posted to ${slug}#${pr}`);
    } catch (error) {
      button.disabled = false;
      button.innerHTML = `<svg><use href="#i-github"/></svg>Post review to GitHub`;
      toast(`Post failed · ${error.message}`, "error");
    } finally {
      state.posting = false;
    }
  }

  // ---------- wiring -------------------------------------------------------
  function init() {
    if (!connectBtn || !reviewModal) return;
    connectBtn.addEventListener("click", openConnect);
    $("#patConnectBtn").addEventListener("click", connect);
    $("#oauthConnectBtn").addEventListener("click", startOauthConnect);
    $("#patInput").addEventListener("keydown", (event) => { if (event.key === "Enter") void connect(); });
    $$(".modal-close", connectModal).forEach((button) => button.addEventListener("click", closeConnect));
    connectModal.addEventListener("click", (event) => { if (event.target === connectModal) closeConnect(); });
    const runLogBtn = $("#runLogBtn");
    if (runLogBtn) runLogBtn.addEventListener("click", () => {
      const url = state.review && state.review.run && state.review.run.html_url;
      if (url) window.open(url, "_blank", "noopener");
      else toast("No run yet — start a review first");
    });
    // live validation of the PR URL field (check = valid, x = invalid)
    const prUrlInput = $("#prUrl");
    const urlState = $("#urlState");
    if (prUrlInput && urlState) {
      const syncUrlState = () => {
        const value = prUrlInput.value.trim();
        if (!value) { urlState.innerHTML = ""; urlState.className = ""; return; }
        const valid = !!parsePrUrl(value);
        urlState.innerHTML = valid
          ? '<svg><use href="#i-check"/></svg>'
          : '<svg><use href="#i-x"/></svg>';
        urlState.className = valid ? "ok" : "bad";
      };
      prUrlInput.addEventListener("input", syncUrlState);
      syncUrlState();
    }
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !connectModal.hidden) closeConnect();
      if (event.key === "Tab" && !connectModal.hidden && window.__proofTrapFocus) {
        window.__proofTrapFocus(connectModal, event);
      }
    });
    // topbar run chip → jump back into the run or its result
    const runChip = $("#runChip");
    if (runChip) runChip.addEventListener("click", () => {
      if (state.chipMode === "ready" && state.review) openExistingResult();
      else if (state.chipMode === "failed") openRunProgress();
      else if (state.chipMode === "running") openRunProgress();
    });
    // open-PR picker: refresh when the modal opens, on URL edits, after auth
    document.addEventListener("proof:review-open", () => void refreshPrPicker());
    document.addEventListener("proof:auth", () => void refreshPrPicker());
    let pickerTimer = null;
    const prUrlForPicker = $("#prUrl");
    if (prUrlForPicker) prUrlForPicker.addEventListener("input", () => {
      window.clearTimeout(pickerTimer);
      pickerTimer = window.setTimeout(() => void refreshPrPicker(), 350);
    });
    renderDecisions();
    // expose handoff for app.js + views.js
    window.__proofLive = {
      startFromUrl,
      openConnect,
      gh,
      parseReview,
      toast,
      fetchRunStats,
      refreshProofStatus: syncProofStatus,
      postReviewTo: async (slug, pr, event, body) => {
        const posted = await gh("POST", `/repos/${slug}/pulls/${pr}/reviews`, {
          event,
          body: body || "PixelProof live review — see the automated review above for evidence, visuals and cost.",
        });
        const url = (posted && posted.html_url) || `https://github.com/${slug}/pull/${pr}`;
        recordDecision({ slug, pr, event, note: body || "", at: new Date().toISOString(), url });
        return url;
      },
      isConnected: () => !!token.get() && !!state.user,
      getUser: () => state.user,
      getReview: () => state.review,
      hasLiveReview: () => !!state.review,
      refreshAuth: () => void syncConnectUi(),
      exportMarkdown,
      exportJson,
      viewRun: openExistingResult,
      getDecisions,
    };
    void syncConnectUi();
  }

  init();
})();
