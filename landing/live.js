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
    run: null,
    repoMeta: null,
    review: null,
    posting: false,
  };

  // ---------- helpers -----------------------------------------------------
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function toast(message, kind) {
    const region = $("#toastRegion");
    if (!region) return;
    const node = document.createElement("div");
    node.className = "toast" + (kind === "error" ? " error" : "");
    node.innerHTML = `<i><svg><use href="#${kind === "error" ? "i-x" : "i-check"}"/></svg></i><span>${esc(message)}</span>`;
    region.appendChild(node);
    window.setTimeout(() => {
      node.classList.add("out");
      window.setTimeout(() => node.remove(), 220);
    }, 3200);
  }

  const token = {
    get: () => localStorage.getItem(TOKEN_KEY) || "",
    set: (value) => localStorage.setItem(TOKEN_KEY, value),
    clear: () => localStorage.removeItem(TOKEN_KEY),
  };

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
    return res.status === 204 ? null : res.json();
  }

  // ---------- connect UI --------------------------------------------------
  const connectBtn = $("#connectBtn");
  const connectModal = $("#connectModal");

  function openConnect() {
    const account = $("#connectAccount");
    const input = $("#patInput");
    if (token.get() && state.user) {
      account.hidden = false;
      account.innerHTML = `<span class="user-avatar">${esc((state.user.login || "?").slice(0, 2).toUpperCase())}</span>
        <span><strong>@${esc(state.user.login)}</strong><small>Connected · ${esc(state.user.name || "GitHub")}</small></span>
        <button type="button" class="btn-link danger" id="patDisconnect">Disconnect</button>`;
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
    connectModal.hidden = true;
    if ($("#newReviewModal") && $("#newReviewModal").hidden) document.body.style.overflow = "";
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
    const match = String(value).trim().match(/^https?:\/\/github\.com\/([^/\s]+)\/([^/\s]+)\/pull\/(\d+)/i);
    if (!match) return null;
    return { owner: match[1], repo: match[2].replace(/\.git$/i, ""), pr: Number(match[3]) };
  }

  function stopPolling() {
    if (state.poll) { window.clearInterval(state.poll); state.poll = null; }
  }

  function startFromUrl() {
    if (!token.get()) {
      state.pendingStart = startFromUrl;
      openConnect();
      return;
    }
    const target = parsePrUrl($("#prUrl").value);
    if (!target) { toast("Enter a pull request URL like https://github.com/owner/repo/pull/12", "error"); return; }
    stopPolling();
    state.run = null;
    state.review = null;
    // open the modal if this started from Re-run / pending-after-connect
    reviewModal.hidden = false;
    document.body.style.overflow = "hidden";
    showPhase("run");
    setSteps([{ label: "Connecting to GitHub", state: "active" }]);
    setProgress("Checking the PixelProof workflow on this repository…", 12);
    void runReview(target);
  }

  async function runReview(target) {
    const { owner, repo, pr } = target;
    const slug = `${owner}/${repo}`;
    try {
      const repoMeta = await gh("GET", `/repos/${slug}`);
      state.repoMeta = repoMeta;
      setSteps([
        { label: `Repository ${slug}`, state: "done" },
        { label: "Locating PixelProof workflow", state: "active" },
      ]);
      setProgress(`Default branch ${repoMeta.default_branch} · looking for the workflow…`, 24);

      const workflows = await gh("GET", `/repos/${slug}/actions/workflows`);
      const workflow = (workflows.workflows || []).find(
        (wf) => wf.state === "active" && /pixelproof/i.test(`${wf.path} ${wf.name}`)
      );
      if (!workflow) {
        setSteps([
          { label: `Repository ${slug}`, state: "done" },
          { label: "PixelProof workflow not installed", state: "error" },
        ]);
        setProgress("Copy .github/workflows/proof.yml from the PixelProof repo into this repository and add the NEBIUS_API_KEY secret, then retry.", 100);
        toast("Workflow not installed in this repository", "error");
        return;
      }

      setSteps([
        { label: `Repository ${slug}`, state: "done" },
        { label: `Workflow ${workflow.name}`, state: "done" },
        { label: `Dispatching review of PR #${pr}`, state: "active" },
      ]);
      setProgress(`Queueing a live pipeline run for ${slug}#${pr}…`, 38);
      const dispatchedAt = Date.now();
      await gh("POST", `/repos/${slug}/actions/workflows/${workflow.id}/dispatches`, {
        ref: repoMeta.default_branch,
        inputs: { pr: String(pr) },
      });

      setSteps([
        { label: `Repository ${slug}`, state: "done" },
        { label: `Workflow ${workflow.name}`, state: "done" },
        { label: `PR #${pr} dispatched`, state: "done" },
        { label: "Waiting for a runner", state: "active" },
      ]);
      setProgress("Run dispatched — waiting for GitHub Actions to pick it up…", 50);
      toast("Live run dispatched to GitHub Actions");

      const deadline = Date.now() + 15 * 60 * 1000;
      state.poll = window.setInterval(async () => {
        try {
          if (Date.now() > deadline) {
            stopPolling();
            setProgress("Timed out waiting for the run — open the Actions tab to check.", 100);
            toast("Timed out waiting for the run", "error");
            return;
          }
          const runs = await gh("GET", `/repos/${slug}/actions/runs?per_page=15`);
          const run = (runs.workflow_runs || []).find(
            (r) =>
              r.path === workflow.path &&
              ["workflow_dispatch", "repository_dispatch"].includes(r.event) &&
              Date.parse(r.created_at) >= dispatchedAt - 20000
          );
          if (!run) return;
          state.run = run;
          await renderRunProgress(slug, run);
          if (run.status === "completed") {
            stopPolling();
            if (run.conclusion === "success") await loadReview(slug, pr, run);
            else failRun(slug, run);
          }
        } catch (error) {
          stopPolling();
          setProgress(`Polling failed · ${error.message}`, 100);
          toast(`Polling failed · ${error.message}`, "error");
        }
      }, 3000);
    } catch (error) {
      setSteps([{ label: "Launch failed", state: "error" }]);
      setProgress(error.message, 100);
      toast(error.message, "error");
    }
  }

  async function renderRunProgress(slug, run) {
    const jobs = await gh("GET", `/repos/${slug}/actions/runs/${run.id}/jobs`);
    const job = (jobs.jobs || [])[0];
    const steps = [];
    if (run.status === "queued") steps.push({ label: "Runner queued", state: "active" });
    if (job) {
      for (const step of job.steps || []) {
        const stepState = step.conclusion === "success" ? "done" : step.conclusion ? "error" : "active";
        steps.push({ label: step.name, state: stepState });
      }
    } else {
      steps.push({ label: "Runner assigned — installing PixelProof", state: "active" });
    }
    setSteps(steps);
    const statusText = run.status === "completed" ? `Run ${run.conclusion}` : `Run ${run.status}`;
    setProgress(`${statusText} · ${Math.max(1, Math.round((Date.now() - Date.parse(run.created_at)) / 1000))}s elapsed · run #${run.run_number}`, run.status === "completed" ? 100 : 66);
  }

  function failRun(slug, run) {
    setSteps([{ label: `Pipeline ${run.conclusion}`, state: "error" }]);
    setProgress(`The run failed — open the log to inspect it.`, 100);
    const copy = $("#progressCopy");
    copy.innerHTML = `The run failed — <a href="${esc(run.html_url)}" target="_blank" rel="noopener">open the Actions log</a> to inspect it.`;
    toast("Pipeline failed — check the Actions log", "error");
  }

  async function loadReview(slug, pr, run) {
    setSteps([
      { label: "Pipeline succeeded", state: "done" },
      { label: "Fetching the posted review", state: "active" },
    ]);
    setProgress("Pipeline green — reading the review from the PR…", 92);
    const [comments, reviews] = await Promise.all([
      gh("GET", `/repos/${slug}/issues/${pr}/comments?per_page=100`),
      gh("GET", `/repos/${slug}/pulls/${pr}/reviews?per_page=100`),
    ]);
    const since = Date.parse(run.created_at) - 120000;
    const candidates = [
      ...(comments || []).map((c) => ({ body: c.body, at: c.created_at, url: c.html_url, user: (c.user || {}).login || "" })),
      ...(reviews || []).map((r) => ({ body: r.body, at: r.submitted_at, url: r.html_url, user: (r.user || {}).login || "", state: r.state })),
    ]
      .filter((c) => c.body && /pixelproof|pixel change|proof requests|proof ·/i.test(c.body))
      .filter((c) => !c.at || Date.parse(c.at) >= since)
      .sort((a, b) => (Date.parse(b.at || 0) - Date.parse(a.at || 0)) || (b.user.includes("bot") ? 1 : 0));
    const comment = candidates.find((c) => c.user === "github-actions[bot]") || candidates[0];
    if (!comment) {
      setSteps([{ label: "Run succeeded but no review was found on the PR", state: "error" }]);
      setProgress("Check the run log.", 100);
      toast("No review found on the PR", "error");
      return;
    }
    state.review = { comment, run, slug, pr, parsed: parseReview(comment.body) };
    // re-open the modal if the user closed it while the run was in flight
    reviewModal.hidden = false;
    document.body.style.overflow = "hidden";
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

    const imgsHtml = parsed.pairs.length
      ? `<h4>Visual evidence <span class="live-count">${parsed.pairs.length} viewports</span></h4>
         <div class="live-imgs">${parsed.pairs
           .map(
             (pair, i) => `<figure>
               <figcaption><span>BASE</span><span>HEAD</span></figcaption>
               <div class="pair">
                 <img src="${esc(pair.base)}" alt="Base screenshot" loading="lazy" />
                 <img src="${esc(pair.head)}" alt="Head screenshot" loading="lazy" />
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
        <a href="${esc(run.html_url)}" target="_blank" rel="noopener">logs ↗</a></div>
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
      <p class="live-decision-hint">Posts a real review on
        <a href="https://github.com/${esc(slug)}/pull/${pr}" target="_blank" rel="noopener">${esc(slug)}#${pr}</a>
        as @${esc((state.user || {}).login || "you")} — visible to everyone.</p>`;

    $("#livePostBtn").addEventListener("click", postDecision);
    $("#liveAgainBtn").addEventListener("click", () => startFromUrl());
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
      await gh("POST", `/repos/${slug}/pulls/${pr}/reviews`, {
        event,
        body: note || fallback,
      });
      button.innerHTML = `<svg><use href="#i-check"/></svg>Posted`;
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
    $("#patInput").addEventListener("keydown", (event) => { if (event.key === "Enter") void connect(); });
    $$(".modal-close", connectModal).forEach((button) => button.addEventListener("click", closeConnect));
    connectModal.addEventListener("click", (event) => { if (event.target === connectModal) closeConnect(); });
    const runLogBtn = $("#runLogBtn");
    if (runLogBtn) runLogBtn.addEventListener("click", () => {
      const url = state.review && state.review.run && state.review.run.html_url;
      if (url) window.open(url, "_blank", "noopener");
      else toast("Demo run · no live run to open yet");
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !connectModal.hidden) closeConnect();
    });
    // expose handoff for app.js + views.js
    window.__proofLive = {
      startFromUrl,
      openConnect,
      gh,
      parseReview,
      postReviewTo: async (slug, pr, event, body) => {
        await gh("POST", `/repos/${slug}/pulls/${pr}/reviews`, {
          event,
          body: body || "PixelProof live review — see the automated review above for evidence, visuals and cost.",
        });
        return true;
      },
      isConnected: () => !!token.get() && !!state.user,
      getUser: () => state.user,
      getReview: () => state.review,
      hasLiveReview: () => !!state.review,
      refreshAuth: () => void syncConnectUi(),
    };
    void syncConnectUi();
  }

  init();
})();
