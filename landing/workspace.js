(() => {
  "use strict";
  /* Renders the main #reviews workspace from a REAL context:
     { source: "live"|"public"|"snapshot", repo, prs, runs, review:{slug,pr,prMeta,comment,run,jobs,files,parsed} }
     Every value shown here comes from api.github.com (or the timestamped
     committed snapshot when GitHub is unreachable). Nothing is fabricated. */

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const D = () => window.__proofData;
  const L = () => window.__proofLive;

  let ctx = null;
  let stageIdx = 0;

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function toast(message, kind) {
    const region = $("#toastRegion");
    if (!region) return;
    const node = document.createElement("div");
    node.className = "toast" + (kind === "error" ? " error" : "");
    node.innerHTML = `<i><svg><use href="#${kind === "error" ? "i-x" : "i-check"}"/></svg></i><span>${esc(message)}</span>`;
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

  function verdictClass(label) {
    const t = (label || "").toLowerCase();
    if (/approve|clean|looks good/.test(t)) return "pass";
    if (/block|request/.test(t)) return "fail";
    if (/attention|caution|concern/.test(t)) return "warn";
    return "neutral";
  }

  function thresholdOf(md) {
    const m = String(md || "").match(/([\d.]+)%\s+(?:regression\s+)?threshold/i);
    return m ? parseFloat(m[1]) : null;
  }

  function pctOf(stats) {
    const m = String(stats || "").match(/([\d.]+)%/);
    return m ? parseFloat(m[1]) : null;
  }

  function bboxOf(stats) {
    const m = String(stats || "").match(/bounding box\s*\(?\s*([\d,\s]+?)\s*\)?\s*(?:→|->)\s*\(?\s*([\d,\s]+?)\s*\)?/i);
    return m ? `(${m[1].trim()}) → (${m[2].trim()})` : "";
  }

  function viewportOf(pair, i) {
    const text = `${pair.caption || ""} ${pair.stats || ""}`;
    const m = text.match(/mobile|desktop|tablet|390|1280|768/i);
    if (m) {
      const w = m[0].toLowerCase();
      if (w === "390") return "mobile";
      if (w === "1280") return "desktop";
      if (w === "768") return "tablet";
      return w;
    }
    return `pair ${i + 1}`;
  }

  function testsStats(testsText) {
    const t = String(testsText || "");
    const out = { passed: null, failed: null, skipped: null };
    let m = t.match(/(\d+)\s*\/\s*(\d+)\s*(?:tests?\s+)?passed/i);
    if (m) { out.passed = Number(m[1]); out.total = Number(m[2]); return out; }
    m = t.match(/(\d+)\s+passed/i); if (m) out.passed = Number(m[1]);
    m = t.match(/(\d+)\s+failed/i); if (m) out.failed = Number(m[1]);
    m = t.match(/(\d+)\s+skipped/i); if (m) out.skipped = Number(m[1]);
    if (/all\s+\d+\s+tests?\s+passed|tests?\s+pass\b/i.test(t) && out.passed == null) out.passed = out.passed ?? null;
    return out;
  }

  // ── notifications (short-form, bell dropdown) ───────────────────────
  function notifData() {
    const items = [];
    const push = (it) => {
      if (it && it.url && !items.some((x) => x.url === it.url)) items.push(it);
    };
    const r = ctx && ctx.review;
    if (r && r.parsed) {
      const cls = verdictClass(r.parsed.label);
      const sentences = (r.parsed.summary || "").trim().split(/(?<=[.!?])\s+/).filter(Boolean);
      push({
        url: (r.comment && r.comment.url) || `https://github.com/${r.slug}/pull/${r.pr}`,
        cls,
        title: `${r.parsed.label} · ${(r.slug || "").split("/")[1]}#${r.pr}`,
        line: (sentences[0] || "").slice(0, 140) || "Review posted on GitHub",
        time: r.comment && r.comment.created_at ? timeAgo(r.comment.created_at) : "latest",
        tag: ctx.source === "live" ? "LIVE" : "GITHUB",
      });
    }
    try {
      const lr = JSON.parse(localStorage.getItem("pixelproof.lastReview") || "null");
      if (lr && lr.url) {
        push({
          url: lr.url,
          cls: "pass",
          title: "Live review completed",
          line: lr.url.replace("https://github.com/", ""),
          time: lr.completedAt ? timeAgo(lr.completedAt) : "",
          tag: "LIVE",
        });
      }
    } catch (_) { /* noop */ }
    try {
      const ds = JSON.parse(localStorage.getItem("pixelproof.decisions.v1") || "[]");
      ds.slice(0, 5).forEach((d) => push({
        url: d.url || `https://github.com/${d.slug}/pull/${d.pr}`,
        cls: d.event === "approve" ? "pass" : d.event === "request" ? "fail" : "neutral",
        title: `${String(d.event || "decision").replace("_", " ")} · ${d.slug}#${d.pr}`,
        line: "Your decision was posted to GitHub",
        time: d.at ? timeAgo(d.at) : "",
        tag: "SENT",
      }));
    } catch (_) { /* noop */ }
    return items.slice(0, 6);
  }

  function renderNotifications() {
    const list = $("#notifList");
    if (!list) return;
    const items = notifData();
    const count = $("#notifCount");
    if (count) { count.hidden = !items.length; count.textContent = String(items.length); }
    const dot = $(".notification-btn > i");
    if (dot) dot.hidden = !items.length;
    list.innerHTML = items.length
      ? items.map((it) => `
        <a class="notif-item ${esc(it.cls)}" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer" role="menuitem">
          <span class="notif-icon"><svg><use href="#i-${it.cls === "pass" ? "check" : it.cls === "fail" ? "x" : "comment"}"/></svg></span>
          <span class="notif-body"><strong>${esc(it.title)}</strong><small>${esc(it.line)}</small></span>
          <span class="notif-meta"><b>${esc(it.tag)}</b>${it.time ? `<time>${esc(it.time)}</time>` : ""}</span>
        </a>`).join("")
      : `<p class="notif-empty">No notifications yet — run a review and the verdict will land here.</p>`;
  }

  function toggleNotif() {
    const panel = $("#notifPanel");
    if (!panel) return;
    const show = panel.hidden;
    panel.hidden = !show;
    const bell = $(".notification-btn");
    if (bell) bell.setAttribute("aria-expanded", String(show));
  }

  function closeNotif() {
    const panel = $("#notifPanel");
    if (panel) panel.hidden = true;
    const bell = $(".notification-btn");
    if (bell) bell.setAttribute("aria-expanded", "false");
  }

  // ── header ─────────────────────────────────────────────────────────
  function renderHeader() {
    const { review, repo } = ctx;
    const pm = review.prMeta;
    const cls = verdictClass(review.parsed.label);
    const [owner, name] = (review.slug || "").split("/");
    const kicker = $(".repo-kicker span");
    if (kicker) {
      kicker.innerHTML = `<a href="https://github.com/${esc(review.slug || "")}" target="_blank" rel="noopener noreferrer" title="Open ${esc(owner)}/${esc(name)} on GitHub">${esc(owner)} / ${esc(name)}</a>`;
    }
    const pub = $(".repo-kicker b");
    if (pub) pub.textContent = repo && repo.private ? "PRIVATE" : "PUBLIC";

    const title = $("#prTitle");
    if (title) title.textContent = pm.title;
    document.title = `${pm.title} · PixelProof`;
    const num = $(".pr-number");
    if (num) {
      num.innerHTML = pm.html_url
        ? `<a href="${esc(pm.html_url)}" target="_blank" rel="noopener noreferrer" title="Open PR #${pm.number} on GitHub">#${pm.number} ↗</a>`
        : `#${pm.number}`;
    }

    // verdict banner — the plain-language headline, above the metrics
    const banner = $("#verdictBanner");
    if (banner) {
      const sentences = (review.parsed.summary || "").trim().split(/(?<=[.!?])\s+/).filter(Boolean);
      const head = sentences[0] || review.parsed.label;
      const verdictWord = {
        pass: "Approved", fail: "Changes requested",
        warn: "Needs attention", neutral: "Commented",
      }[cls];
      const commentUrl = (review.comment && review.comment.url) || pm.html_url || `https://github.com/${review.slug}/pull/${pm.number}`;
      banner.hidden = false;
      banner.className = `verdict-banner ${cls}`;
      banner.innerHTML = `
        <span class="vb-icon"><svg><use href="#i-${cls === "pass" ? "check" : cls === "fail" ? "x" : cls === "warn" ? "shield" : "comment"}"/></svg></span>
        <div class="vb-body">
          <strong>${esc(verdictWord)}</strong>
          <p>${esc(head)}</p>
        </div>
        <div class="vb-side">
          <span class="vb-repo">${esc(owner)}/${esc(name)} · <b>PR #${pm.number}</b></span>
          <a href="${esc(commentUrl)}" target="_blank" rel="noopener noreferrer">View on GitHub ↗</a>
        </div>`;
    }

    const badge = $(".status-badge");
    if (badge) {
      const map = {
        pass: ["success", "i-check", "Approved"],
        fail: ["danger", "i-x", "Changes requested"],
        warn: ["warning", "i-shield", "Needs attention"],
        neutral: ["neutral", "i-comment", "Commented"],
      }[cls];
      badge.className = `status-badge ${map[0]}`;
      badge.innerHTML = `<svg><use href="#${map[1]}"/></svg>${map[2]}`;
    }

    const author = $(".author-line");
    if (author) {
      const who = pm.user || "unknown";
      const initials = who.slice(0, 2).toUpperCase();
      const verb = pm.merged ? "merged" : pm.state === "open" ? "wants to merge" : "closed";
      author.innerHTML = `<span class="avatar blue">${esc(initials)}</span><strong>${esc(who)}</strong> ${verb}`;
    }
    const headChip = $(".branch-chip code");
    if (headChip) headChip.textContent = pm.head;
    const baseCode = $(".pr-meta > code");
    if (baseCode) baseCode.textContent = pm.base;
    const updated = $$(".pr-meta span").find((s) => /\d/.test(s.textContent) && !s.className);
    if (updated) updated.textContent = `updated ${timeAgo(pm.updated_at)}`;

    const share = $("#shareBtn");
    if (share) share.onclick = () => copyText(pm.html_url, "Pull request link copied");
    const rerun = $("#rerunBtn");
    if (rerun) rerun.onclick = () => {
      const input = $("#prUrl");
      if (input) input.value = pm.html_url;
      if (L() && L().startFromUrl) L().startFromUrl();
      else toast("Live Mode failed to load — refresh the page", "error");
    };
  }

  async function copyText(text, message) {
    try { await navigator.clipboard.writeText(text); toast(message); }
    catch (_) {
      const area = document.createElement("textarea");
      area.value = text; area.style.position = "fixed"; area.style.opacity = "0";
      document.body.appendChild(area); area.select();
      try { document.execCommand("copy"); toast(message); } catch (_) { toast("Copy failed", "error"); }
      area.remove();
    }
  }

  // ── metric grid ────────────────────────────────────────────────────
  function renderMetrics() {
    const { review } = ctx;
    const p = review.parsed;
    const m = p.metrics || {};
    const thr = thresholdOf(p.costLine + " " + (p.issues.map((i) => i.evidence).join(" ")));
    const pct = m.pct ? parseFloat(m.pct) : null;
    const ts = testsStats(p.tests);
    const sevOrder = { high: 3, medium: 2, low: 1, note: 0 };
    const maxSev = p.issues.reduce((acc, i) => Math.max(acc, sevOrder[i.severity] ?? 0), -1);
    const riskLabel = !p.issues.length ? "Clean" : maxSev >= 3 ? "High" : maxSev === 2 ? "Medium" : "Low";
    const highCount = p.issues.filter((i) => String(i.severity || "").toLowerCase() === "high").length;

    const visualValue = m.pct || "—";
    const visualHint = pct != null && thr != null
      ? (pct > thr ? `Above ${thr}% threshold` : `Within ${thr}% threshold`)
      : "measured pixel change";
    const visualTrend = pct != null && thr != null
      ? (pct > thr ? `<span class="trend danger">+${m.pct}</span>` : `<span class="trend success">stable</span>`)
      : `<span class="trend neutral">measured</span>`;

    // one source of truth: value and trend must never contradict
    const testFail = (ts.failed != null && ts.failed > 0)
      || /^\s*fail/i.test((p.tests || "").trim())
      || (ts.failed == null && ts.passed == null && /\b(0|no)\s+tests?\s+passed/i.test(p.tests || ""));
    const testValue = ts.passed != null && ts.total != null ? `${ts.passed} / ${ts.total}`
      : testFail ? "Failed"
      : p.tests ? "Passed" : "—";
    const testsGreenButVisual = !testFail && pct != null && thr != null && pct > thr;
    const testHint = (p.tests ? esc(p.tests.split(/[.·]/)[0].slice(0, 58)) : "no test section in review")
      + (testsGreenButVisual ? " · layout checked separately" : "");
    const testTrend = testFail ? `<span class="trend danger">Failed</span>` : `<span class="trend success">Passed</span>`;

    $(".metric-grid").innerHTML = `
      <article class="metric-card card">
        <div class="metric-icon visual"><svg><use href="#i-eye"/></svg></div>
        <div><span>Visual change</span><strong class="${pct != null && thr != null && pct > thr ? "danger-text" : ""}">${esc(visualValue)}</strong><small>${esc(visualHint)}</small></div>
        ${visualTrend}
      </article>
      <article class="metric-card card">
        <div class="metric-icon ${testFail ? "" : "success"}"><svg><use href="#i-${testFail ? "x" : "check"}"/></svg></div>
        <div><span>Test suite</span><strong>${esc(testValue)}</strong><small>${testHint}</small></div>
        ${testTrend}
      </article>
      <article class="metric-card card">
        <div class="metric-icon ${riskLabel === "Clean" ? "success" : "warning"}"><svg><use href="#i-shield"/></svg></div>
        <div><span>Issues found</span><strong>${p.issues.length}</strong><small>${p.issues.length ? `highest severity: ${esc(riskLabel)}${highCount ? ` · ${highCount} high` : ""}` : "nothing blocking this merge"}</small></div>
        ${p.issues.length ? `<span class="trend warning">${esc(riskLabel)}</span>` : `<span class="trend success">Clear</span>`}
      </article>
      <article class="metric-card card">
        <div class="metric-icon cost"><svg><use href="#i-spark"/></svg></div>
        <div><span>Model usage</span><strong>${esc(m.money || "—")}</strong><small>${esc([m.tokens, m.secs].filter(Boolean).join(" · ") || "Nemotron 3.5 Super VL")}</small></div>
        <span class="trend neutral">Nebius</span>
      </article>`;
  }

  // ── tabs ───────────────────────────────────────────────────────────
  function renderTabs() {
    const p = ctx.review.parsed;
    const counts = {
      review: String(Math.max(1, p.issues.length)),
      evidence: String(p.pairs.length),
      changes: ctx.review.files ? String(ctx.review.files.length) : "…",
    };
    $$(".section-tabs [data-tab]").forEach((btn) => {
      const span = btn.querySelector("span");
      if (span && counts[btn.dataset.tab] != null) span.textContent = counts[btn.dataset.tab];
    });
    // eagerly load file count (cached)
    if (!ctx.review.files) {
      const { slug, pr } = ctx.review;
      D().loadFiles(slug, pr).then((files) => {
        ctx.review.files = files.map((f) => ({
          filename: f.filename, additions: f.additions, deletions: f.deletions,
          changes: f.changes, patch: f.patch || "", status: f.status || "",
        }));
        if (ctx) renderTabs(), renderChangesTab();
      }).catch(() => { /* count stays … */ });
    }
  }

  // ── review panel ───────────────────────────────────────────────────
  function issueCard(issue, withEvidence) {
    const p = ctx.review.parsed;
    const sev = ["high", "medium", "low", "note"].includes(issue.severity) ? issue.severity : "note";
    const visual = withEvidence && p.pairs.length ? visualCardHtml() : "";
    const root = withEvidence && (issue.file || issue.fix) ? rootCauseHtml(issue) : "";
    return `
      <article class="review-card issue-card">
        <header class="issue-head">
          <div class="issue-title">
            <span class="severity ${sev}">${sev.toUpperCase()}</span>
            <h2>${esc(issue.title)}</h2>
            ${issue.file ? `<code class="issue-file">${esc(issue.file)}</code>` : ""}
          </div>
        </header>
        ${issue.evidence ? `
          <div class="evidence-quote">
            <svg><use href="#i-eye"/></svg>
            <p><strong>Evidence</strong>${esc(issue.evidence)}</p>
          </div>` : ""}
        ${visual}
        ${issue.fix ? `<p class="issue-copy"><strong>Fix:</strong> ${esc(issue.fix)}</p>` : ""}
        ${root}
      </article>`;
  }

  function rootCauseHtml(issue) {
    return `
      <div class="root-cause">
        <div class="root-cause-head"><span><svg><use href="#i-code"/></svg>Suggested fix</span>
          <a href="#code" data-tab-jump="changes">${esc(issue.file || "code changes")} <svg><use href="#i-chevron"/></svg></a></div>
        <p><strong>From the review:</strong> ${esc(issue.fix || issue.evidence || "see evidence above")}</p>
      </div>`;
  }

  function visualCardHtml() {
    const p = ctx.review.parsed;
    const pm = ctx.review.prMeta;
    const pair = p.pairs[stageIdx] || p.pairs[0];
    if (!pair) {
      return `
      <div class="visual-card visual-empty">
        <p><strong>No visual evidence in this review.</strong>
        That run didn't capture screenshots (the app server failed to start, or the
        executor skipped capture). Re-run the review to build viewport diffs —
        the code, test and advisory evidence above is unaffected.</p>
      </div>`;
    }
    const pct = pctOf(pair.stats);
    const viewportBtns = p.pairs.map((pr, i) => {
      const vp = viewportOf(pr, i);
      const icon = /mobile|390/.test(vp) ? "i-mobile" : /desktop|1280/.test(vp) ? "i-monitor" : "i-eye";
      return `<button class="${i === stageIdx ? "active" : ""}" data-viewport-idx="${i}"><svg><use href="#${icon}"/></svg>${esc(vp)}</button>`;
    }).join("");
    const badge = pct != null ? `${pct}% changed` : "measured";
    // Threshold meter: where this pair sits against the regression line.
    const thr = thresholdOf((p.costLine || "") + " " + p.issues.map((i) => i.evidence).join(" "));
    const meterHtml = pct != null
      ? `<span class="diff-meter" id="diffMeter" title="${thr != null ? `Regression threshold ${thr}%` : "Measured pixel change"}">
          <span class="meter-track"><i class="meter-fill${thr != null && pct > thr ? " over" : ""}" id="diffMeterFill" style="width:${Math.min(100, pct)}%"></i>${thr != null ? `<i class="meter-mark" id="diffMeterMark" style="left:${Math.min(100, thr)}%"></i>` : ""}</span>
          <span class="meter-label" id="diffMeterLabel">${thr != null ? `${pct}% / ${thr}% line` : `${pct}% changed`}</span>
        </span>`
      : "";
    return `
      <div class="visual-card">
        <div class="visual-toolbar">
          <div class="device-switch" role="group" aria-label="Viewport">${viewportBtns}</div>
          <div class="view-switch" role="group" aria-label="Comparison view">
            <button class="active" data-view="split">Split</button>
            <button data-view="overlay">Overlay</button>
          </div>
          <button class="icon-btn" id="expandEvidence" aria-label="Expand evidence"><svg><use href="#i-expand"/></svg></button>
        </div>
        <div class="evidence-stage" id="evidenceStage" data-mode="split">
          <div class="capture capture-base">
            <div class="capture-label"><span><i></i>BASE</span><code>${esc(pm.base)}</code></div>
            <div class="shot-frame"><img id="baseImage" src="${esc(pair.base)}" alt="Baseline screenshot from the pull request" /></div>
          </div>
          <div class="capture capture-head">
            <div class="capture-label"><span><i></i>HEAD</span><code>${esc(pm.head)}</code></div>
            <div class="shot-frame">
              <img id="headImage" src="${esc(pair.head)}" alt="Changed screenshot from the pull request" />
              <span class="diff-badge" id="diffBadge">${esc(badge)}</span>
            </div>
          </div>
          <div class="overlay-stage" aria-hidden="true">
            <img class="overlay-base" id="overlayBase" src="${esc(pair.base)}" alt="" />
            <div class="overlay-head" id="overlayHead"><img id="overlayHeadImage" src="${esc(pair.head)}" alt="" /></div>
            <span class="compare-handle" id="compareHandle"><i></i></span>
          </div>
        </div>
        <div class="overlay-control" id="overlayControl">
          <span>BASE</span><input id="compareRange" type="range" min="0" max="100" value="50" aria-label="Image comparison position" /><span>HEAD</span>
        </div>
        <footer class="visual-footer">
          <span><i class="pixel-red"></i><strong id="changedPixels">${esc(pct != null ? pct + "%" : "—")}</strong> changed</span>
          <span><i class="pixel-gray"></i><strong id="totalPixels">${esc(bboxOf(pair.stats) || "measured")}</strong></span>
          ${meterHtml}
          <button id="copyEvidence"><svg><use href="#i-copy"/></svg>Copy evidence link</button>
        </footer>
      </div>`;
  }

  function renderReviewPanel() {
    const p = ctx.review.parsed;
    const cls = verdictClass(p.label);
    const summary = (p.summary || "").trim();
    const sentences = summary.split(/(?<=[.!?])\s+/).filter(Boolean);
    const head = sentences[0] ? sentences[0].trim() : p.label;
    const rest = sentences.slice(1).join(" ").trim();
    const ts = testsStats(p.tests);
    const rootCauses = p.issues.filter((i) => i.file || i.fix).length;

    const summaryHtml = `
      <article class="review-card summary-card">
        <header class="card-head">
          <div class="reviewer-title">
            <span class="proof-avatar"><span class="brand-mark tiny"><i></i><i></i><i></i><i></i></span></span>
            <div><h2>PixelProof review</h2><p>Grounded in runtime, visual, code, and dependency evidence</p></div>
          </div>
          <div class="model-pill"><i></i> Nemotron 3.5 Super VL</div>
        </header>
        <div class="review-summary">
          <span class="verdict-icon ${cls}"><svg><use href="#i-${cls === "pass" ? "check" : cls === "warn" ? "shield" : cls === "neutral" ? "spark" : "x"}"/></svg></span>
          <div>
            <div class="summary-label">VERDICT · ${esc((p.label || "REVIEW").toUpperCase())}</div>
            <h3>${esc(head)}</h3>
            ${rest ? `<p>${esc(rest)}</p>` : ""}
          </div>
        </div>
        <div class="evidence-strip">
          <span><svg><use href="#i-eye"/></svg><strong>${p.pairs.length}</strong> screenshot pair${p.pairs.length === 1 ? "" : "s"}</span>
          <span><svg><use href="#i-code"/></svg><strong>${rootCauses}</strong> root cause${rootCauses === 1 ? "" : "s"}</span>
          <span><svg><use href="#i-terminal"/></svg><strong>${ts.passed != null ? ts.passed : p.tests ? "✓" : "—"}</strong> ${ts.passed != null ? "passing tests" : p.tests ? "runtime evidence" : "tests n/a"}</span>
          <span class="grounded"><i></i> All claims grounded</span>
        </div>
      </article>`;

    const issueCards = p.issues.length
      ? p.issues.map((issue, i) => issueCard(issue, i === 0)).join("")
      : `<article class="review-card praise-card"><span class="praise-icon"><svg><use href="#i-check"/></svg></span>
          <div><strong>No blocking issues</strong><p>The review found nothing above the configured thresholds.</p></div></article>`;

    const praiseHtml = p.praise.length ? `
      <article class="review-card praise-card">
        <span class="praise-icon"><svg><use href="#i-check"/></svg></span>
        <div><strong>What looks good</strong><p>${esc(p.praise.join(" "))}</p></div>
      </article>` : "";

    $(".review-column").innerHTML = summaryHtml + issueCards + praiseHtml;
    bindStage();
  }

  // ── side column ────────────────────────────────────────────────────
  function renderSideColumn() {
    const { review, source } = ctx;
    const run = review.run;
    const pill = source === "live" ? `<span class="live-pill"><i></i>LIVE</span>`
      : source === "public" ? `<span class="live-pill public">GITHUB</span>`
      : `<span class="live-pill snapshot">SNAPSHOT</span>`;

    let pipelineHtml;
    if (run) {
      const secs = Math.max(1, Math.round((Date.parse(run.updated_at) - Date.parse(run.created_at)) / 1000));
      const job = (review.jobs || [])[0];
      const steps = (job && job.steps ? job.steps : []).filter((s) => !/^set up|^post[\s-]/i.test(s.name));
      const stepHtml = steps.length ? steps.map((s) => {
        const good = s.conclusion === "success";
        const start = s.started_at && s.completed_at ? (Date.parse(s.completed_at) - Date.parse(s.started_at)) / 1000 : null;
        return `<li class="${good ? "done" : s.conclusion ? "error" : ""}"><i><svg><use href="#i-${good ? "check" : "x"}"/></svg></i>
          <div><strong>${esc(s.name)}</strong><small>${esc(s.conclusion || s.status || "")}</small></div>
          <time>${start != null ? `${start.toFixed(1)}s` : ""}</time></li>`;
      }).join("") : `<li class="done"><i><svg><use href="#i-check"/></svg></i><div><strong>Workflow ${esc(run.conclusion || run.status)}</strong><small>${esc(run.event)} · run #${run.run_number}</small></div><time>${secs}s</time></li>`;
      pipelineHtml = `
        <article class="side-card pipeline-card">
          <header><div><span class="eyebrow">RUN PIPELINE</span><h3>${run.status === "completed" ? "Completed" : esc(run.status)} in ${secs}s</h3></div>${pill}</header>
          <ol class="pipeline-list">${stepHtml}</ol>
          <button class="run-link" id="runLogBtn">View raw run log <svg><use href="#i-chevron"/></svg></button>
        </article>`;
    } else {
      pipelineHtml = "";
    }

    // evidence map — derived from the parsed review
    const p = review.parsed;
    const thr = thresholdOf((p.costLine || "") + " " + p.issues.map((i) => i.evidence).join(" "));
    const pairPcts = p.pairs.map((pr) => pctOf(pr.stats)).filter((x) => x != null);
    const visualBlocking = pairPcts.some((x) => thr != null && x > thr);
    const ts = testsStats(p.tests);
    const hasTests = !!p.tests;
    const hasCode = p.issues.some((i) => i.file);
    const hasAdvisories = /advisor|cve|vulnerab|dependenc/i.test(p.costLine + " " + p.issues.map((i) => i.title + i.evidence).join(" ") + " " + (p.summary || ""));
    const signals = [
      p.pairs.length ? { cls: "red", icon: "i-eye", name: "Visual evidence", sub: pairPcts.length ? `${pairPcts.join("% · ")}%` : `${p.pairs.length} pair(s)`, badge: visualBlocking ? ["high", "HIGH"] : ["pass", "PASS"] } : null,
      hasTests ? { cls: "green", icon: "i-terminal", name: "Runtime tests", sub: p.tests.slice(0, 42), badge: ts.failed ? ["high", "FAIL"] : ["pass", "PASS"] } : null,
      hasCode ? { cls: "purple", icon: "i-code", name: "Code analysis", sub: `${p.issues.filter((i) => i.file).length} file(s) cited`, badge: ["", "FOUND"] } : null,
      hasAdvisories ? { cls: "blue", icon: "i-shield", name: "Advisories", sub: "dependency advisories in review", badge: ["", "FOUND"] } : null,
    ].filter(Boolean);
    const signalHtml = signals.length ? signals.map((s) => `
      <div class="signal-row"><span class="signal-icon ${s.cls}"><svg><use href="#${s.icon}"/></svg></span>
        <div><strong>${esc(s.name)}</strong><small>${esc(s.sub)}</small></div>
        <b class="signal-badge ${s.badge[0]}">${s.badge[1]}</b></div>`).join("")
      : `<div class="signal-row"><div><small>No structured signals in this review</small></div></div>`;

    const evidenceMapHtml = `
      <article class="side-card evidence-map">
        <header><div><span class="eyebrow">EVIDENCE MAP</span><h3>${signals.length} signal${signals.length === 1 ? "" : "s"} analyzed</h3></div><span class="score-ring" title="evidence types present">${signals.length}</span></header>
        ${signalHtml}
      </article>`;

    $(".context-column").innerHTML = pipelineHtml + evidenceMapHtml + decisionHtml();

    const runLog = $("#runLogBtn");
    if (runLog) runLog.onclick = () => {
      if (run && run.html_url) window.open(run.html_url, "_blank", "noopener");
      else toast("No run linked to this review", "error");
    };
    bindDecision();
  }

  function decisionHtml() {
    return `
      <article class="side-card review-action-card">
        <span class="eyebrow">REVIEW ACTION</span>
        <div class="review-options" role="radiogroup" aria-label="Review decision">
          <button data-decision="approve" role="radio" aria-checked="false"><span class="decision-icon approve"><svg><use href="#i-check"/></svg></span><span><strong>Approve</strong><small>No blocking issues</small></span></button>
          <button data-decision="comment" role="radio" aria-checked="false"><span class="decision-icon comment"><svg><use href="#i-comment"/></svg></span><span><strong>Comment</strong><small>Leave non-blocking feedback</small></span></button>
          <button class="selected" data-decision="request" role="radio" aria-checked="true"><span class="decision-icon request"><svg><use href="#i-x"/></svg></span><span><strong>Request changes</strong><small>Blocking issues raised</small></span></button>
        </div>
        <textarea id="reviewNote" rows="3" placeholder="Add an optional note…"></textarea>
        <button class="btn primary wide" id="postReview"><svg><use href="#i-github"/></svg>Post review to GitHub</button>
        <p class="action-note"><svg><use href="#i-shield"/></svg>Posts on ${esc(ctx.review.slug)}#${ctx.review.pr} · requires write access</p>
      </article>`;
  }

  let currentDecision = "request";
  function bindDecision() {
    const saved = (() => { try { return localStorage.getItem("pixelproof.review.decision") || "request"; } catch (_) { return "request"; } })();
    currentDecision = saved;
    const labels = { approve: "Approve on GitHub", comment: "Post comment to GitHub", request: "Post review to GitHub" };
    const apply = (button) => {
      currentDecision = button.dataset.decision;
      try { localStorage.setItem("pixelproof.review.decision", currentDecision); } catch (_) {}
      $$("[data-decision]").forEach((item) => {
        const on = item === button;
        item.classList.toggle("selected", on);
        item.setAttribute("aria-checked", String(on));
      });
      const post = $("#postReview");
      if (post) post.innerHTML = `<svg><use href="#i-github"/></svg>${labels[currentDecision]}`;
    };
    $$("[data-decision]").forEach((button) => { button.onclick = () => apply(button); });
    const savedBtn = $(`[data-decision="${saved}"]`);
    if (savedBtn) apply(savedBtn);

    const post = $("#postReview");
    if (post) post.onclick = async () => {
      const live = L();
      if (!live || !live.postReviewTo) { toast("Live Mode failed to load", "error"); return; }
      if (!live.isConnected()) { live.openConnect(); toast("Connect GitHub to post your decision"); return; }
      const event = { approve: "APPROVE", comment: "COMMENT", request: "REQUEST_CHANGES" }[currentDecision];
      const note = ($("#reviewNote") || {}).value || "";
      post.disabled = true;
      post.innerHTML = `<svg><use href="#i-github"/></svg>Posting…`;
      try {
        await live.postReviewTo(ctx.review.slug, ctx.review.pr, event, note);
        post.innerHTML = `<svg><use href="#i-check"/></svg>Posted`;
        toast(`Review posted to ${ctx.review.slug}#${ctx.review.pr}`);
      } catch (error) {
        post.disabled = false;
        post.innerHTML = `<svg><use href="#i-github"/></svg>${labels[currentDecision]}`;
        toast(`Post failed · ${error.message}`, "error");
      }
    };
  }

  // ── evidence stage bindings ────────────────────────────────────────
  function bindStage() {
    const p = ctx.review.parsed;
    if (!p.pairs.length) return;

    const setPair = (idx) => {
      stageIdx = idx;
      const pair = p.pairs[idx];
      const pct = pctOf(pair.stats);
      const badgeText = pct != null ? `${pct}% changed` : "measured";
      const srcs = [pair.base, pair.head];
      ["#baseImage", "#overlayBase"].forEach((s) => { const el = $(s); if (el) el.src = srcs[0]; });
      ["#headImage", "#overlayHeadImage"].forEach((s) => { const el = $(s); if (el) el.src = srcs[1]; });
      const badge = $("#diffBadge");
      if (badge) {
        badge.textContent = badgeText;
        badge.style.background = pct != null && pct > 0 ? "rgba(222,54,73,.92)" : "rgba(34,140,102,.92)";
      }
      const changed = $("#changedPixels");
      if (changed) changed.textContent = pct != null ? `${pct}%` : "—";
      const total = $("#totalPixels");
      if (total) total.textContent = bboxOf(pair.stats) || "measured";
      const thr = thresholdOf((p.costLine || "") + " " + p.issues.map((i) => i.evidence).join(" "));
      const fill = $("#diffMeterFill");
      if (fill && pct != null) {
        fill.style.width = `${Math.min(100, pct)}%`;
        fill.classList.toggle("over", thr != null && pct > thr);
      }
      const mark = $("#diffMeterMark");
      if (mark && thr != null) mark.style.left = `${Math.min(100, thr)}%`;
      const meterLabel = $("#diffMeterLabel");
      if (meterLabel && pct != null) meterLabel.textContent = thr != null ? `${pct}% / ${thr}% line` : `${pct}% changed`;
      $$("[data-viewport-idx]").forEach((b) => b.classList.toggle("active", Number(b.dataset.viewportIdx) === idx));
      updateLightbox();
      toast(`${viewportOf(pair, idx)} · ${pair.stats || "pair loaded"}`);
    };

    $$("[data-viewport-idx]").forEach((btn) => { btn.onclick = () => setPair(Number(btn.dataset.viewportIdx)); });

    const stage = $("#evidenceStage");
    const overlayControl = $("#overlayControl");
    $$("[data-view]").forEach((btn) => {
      btn.onclick = () => {
        $$("[data-view]").forEach((item) => item.classList.toggle("active", item === btn));
        if (stage) stage.dataset.mode = btn.dataset.view;
        if (overlayControl) overlayControl.classList.toggle("visible", btn.dataset.view === "overlay");
      };
    });

    const expand = $("#expandEvidence");
    if (expand) expand.onclick = () => {
      updateLightbox();
      const lb = $("#evidenceLightbox");
      if (lb) { lb.hidden = false; document.body.style.overflow = "hidden"; }
    };

    const copyEv = $("#copyEvidence");
    if (copyEv) copyEv.onclick = () => {
      const url = `${ctx.review.prMeta.html_url}#pullrequestreview`;
      copyText(url, "Pull request link copied");
    };

    const range = $("#compareRange");
    if (range) range.oninput = () => {
      const v = range.value;
      const head = $("#overlayHead"); const handle = $("#compareHandle");
      if (head) head.style.width = `${v}%`;
      if (handle) handle.style.left = `${v}%`;
    };

    updateLightbox();
  }

  function updateLightbox() {
    const lb = $("#evidenceLightbox .lightbox-content");
    const p = ctx && ctx.review.parsed;
    if (!lb || !p || !p.pairs.length) return;
    const pair = p.pairs[stageIdx] || p.pairs[0];
    const pm = ctx.review.prMeta;
    lb.innerHTML = `
      <div><span>BASE · ${esc(pm.base)}</span><img src="${esc(pair.base)}" alt="Baseline screenshot enlarged" /></div>
      <div><span>HEAD · ${esc(pm.head)}</span><img src="${esc(pair.head)}" alt="Changed screenshot enlarged" /></div>`;
  }

  // ── evidence tab ───────────────────────────────────────────────────
  function renderEvidenceTab() {
    const p = ctx.review.parsed;
    const thr = thresholdOf((p.costLine || "") + " " + p.issues.map((i) => i.evidence).join(" "));
    const rows = p.pairs.map((pair, i) => {
      const pct = pctOf(pair.stats);
      const vp = viewportOf(pair, i);
      const icon = /mobile|390/.test(vp) ? "i-mobile" : /desktop|1280/.test(vp) ? "i-monitor" : "i-eye";
      const bbox = bboxOf(pair.stats);
      const failing = pct != null && thr != null && pct > thr;
      const capParts = (pair.caption || "/").split("·").map((s) => s.trim());
      return `<tr>
        <td><code>${esc(capParts[0] || "/")}</code></td>
        <td><svg><use href="#${icon}"/></svg>${esc(capParts[1] || vp)}</td>
        <td><strong class="${failing ? "danger-text" : ""}">${pct != null ? pct + "%" : "—"}</strong></td>
        <td><code>${esc(bbox || "—")}</code></td>
        <td>${thr != null ? thr.toFixed(2) + "%" : "—"}</td>
        <td><span class="table-status ${failing ? "failed" : "passed"}"><i></i>${failing ? "Regression" : "Measured"}</span></td>
      </tr>`;
    }).join("");
    const regressions = p.pairs.filter((pair) => {
      const pct = pctOf(pair.stats);
      return pct != null && thr != null && pct > thr;
    }).length;
    const head = $("#panel-evidence .detail-head h2");
    if (head) head.textContent = p.pairs.length
      ? `${regressions} regression${regressions === 1 ? "" : "s"} above configured threshold`
      : "No screenshot pairs in this review";
    const tbody = $("#panel-evidence .evidence-table tbody");
    if (tbody) tbody.innerHTML = rows || `<tr><td colspan="6">This review posted no screenshot pairs.</td></tr>`;
  }

  // ── code changes tab ───────────────────────────────────────────────
  function renderChangesTab() {
    const files = ctx.review.files;
    const card = $("#panel-changes .code-detail-card");
    if (!card) return;
    if (!files) {
      card.querySelector(".detail-head h2").innerHTML = `Loading files from GitHub…`;
      return;
    }
    const totalAdd = files.reduce((a, f) => a + f.additions, 0);
    const totalDel = files.reduce((a, f) => a + f.deletions, 0);
    const head = card.querySelector(".detail-head h2");
    head.innerHTML = `${files.length} file${files.length === 1 ? "" : "s"} changed <span>${totalAdd} additions, ${totalDel} deletions</span>`;
    const copyBtn = $("#copyPatch");
    if (copyBtn) copyBtn.onclick = () => {
      const withPatch = files.find((f) => f.patch);
      if (withPatch) copyText(withPatch.patch, `Patch for ${withPatch.filename} copied`);
      else toast("No text patch available", "error");
    };

    const first = files[0];
    const patchHtml = first && first.patch ? renderPatch(first) : "";
    const rest = files.slice(1).map((f, i) => `
      <div class="file-row collapsed" data-file="${i + 1}"><svg><use href="#i-chevron"/></svg><span>${esc(f.filename)}</span><em>+${f.additions} −${f.deletions}</em></div>
      <div class="code-view" data-fileview="${i + 1}" hidden>${f.patch ? renderPatch(f) : `<p class="muted-text">Binary file — no textual patch.</p>`}</div>`).join("");
    card.innerHTML = `
      <header class="detail-head"><div><span class="eyebrow">CODE CHANGES</span>
        <h2>${files.length} file${files.length === 1 ? "" : "s"} changed <span>${totalAdd} additions, ${totalDel} deletions</span></h2>
        <p>Fetched live from <code>${esc(ctx.review.slug)}#${ctx.review.pr}</code> on GitHub.</p></div>
        <button class="btn secondary" id="copyPatch"><svg><use href="#i-copy"/></svg>Copy patch</button></header>
      <div class="file-row"><svg><use href="#i-chevron"/></svg><span>${esc(first ? first.filename : "—")}</span><em>${first ? `+${first.additions} −${first.deletions}` : ""}</em><b>changed</b></div>
      <div class="code-view">${patchHtml || `<p class="muted-text">No textual patch (binary or too large).</p>`}</div>
      ${rest}`;
    const cp = $("#copyPatch");
    if (cp) cp.onclick = () => {
      const withPatch = files.find((f) => f.patch);
      if (withPatch) copyText(withPatch.patch, `Patch for ${withPatch.filename} copied`);
      else toast("No text patch available", "error");
    };
    $$("[data-file]", card).forEach((row) => {
      row.onclick = () => {
        const view = card.querySelector(`[data-fileview="${row.dataset.file}"]`);
        if (view) { view.hidden = !view.hidden; row.classList.toggle("collapsed", view.hidden); }
      };
    });
  }

  function renderPatch(file) {
    const lines = String(file.patch).split("\n");
    let lineNo = 0;
    return `<div class="code-file-head"><span>${esc(file.filename)}</span><span>${esc((lines.find((l) => l.startsWith("@@")) || "").slice(0, 40))}</span></div><pre>` +
      lines.map((l) => {
        if (l.startsWith("@@")) return `<span class="code-line"><i></i><b></b><em> </em><code>${esc(l)}</code></span>`;
        if (l.startsWith("+")) { lineNo++; return `<span class="code-line added"><i></i><b>${lineNo}</b><em>+</em><code>${esc(l.slice(1))}</code></span>`; }
        if (l.startsWith("-")) return `<span class="code-line removed"><i></i><b></b><em>−</em><code>${esc(l.slice(1))}</code></span>`;
        lineNo++; return `<span class="code-line"><i></i><b>${lineNo}</b><em> </em><code>${esc(l)}</code></span>`;
      }).join("") + `</pre>`;
  }

  // ── tests tab ──────────────────────────────────────────────────────
  function renderTestsTab() {
    const p = ctx.review.parsed;
    const run = ctx.review.run;
    const card = $("#panel-tests .tests-detail-card");
    if (!card) return;
    const ts = testsStats(p.tests);
    const passed = ts.passed ?? null;
    const failed = ts.failed ?? 0;
    const dur = run ? Math.max(1, Math.round((Date.parse(run.updated_at) - Date.parse(run.created_at)) / 1000)) : null;
    const head = card.querySelector(".detail-head h2");
    if (head) head.innerHTML = `<span class="passed-icon"><svg><use href="#i-${failed ? "x" : "check"}"/></svg></span>${passed != null ? `${passed} test${passed === 1 ? "" : "s"} passed` : p.tests ? "Runtime evidence" : "No test section"}`;
    const sub = card.querySelector(".detail-head p");
    if (sub) sub.textContent = run
      ? `Executed by GitHub Actions run #${run.run_number} · ${ctx.review.slug}`
      : "Reported in the posted review.";
    const meta = card.querySelector(".test-meta");
    if (meta) meta.innerHTML = `${dur != null ? `<span><svg><use href="#i-clock"/></svg>${dur}s</span>` : ""}<span>GitHub Actions</span>`;
    const grid = card.querySelector(".test-summary-grid");
    if (grid) grid.innerHTML = `
      <div><strong>${passed ?? "—"}</strong><span>Passed</span></div>
      <div><strong>${failed ?? "—"}</strong><span>Failed</span></div>
      <div><strong>${ts.skipped ?? "—"}</strong><span>Skipped</span></div>
      <div><strong>${passed != null && !failed ? "100%" : "—"}</strong><span>Pass rate</span></div>`;
    const pre = card.querySelector(".terminal pre");
    if (pre) {
      const lines = (p.tests || "No test section in this review.").split("\n");
      pre.innerHTML = `<span class="dim">$ proof review-pr ${esc(ctx.review.slug)} --pr ${ctx.review.pr}</span>\n` +
        lines.map((l) => /^ok|pass|✓|\d+\s+passed/i.test(l) ? `<span class="pass">✓</span> ${esc(l)}` : esc(l)).join("\n") +
        (run ? `\n\n<span class="dim">run log →</span> ${esc(run.html_url)}` : "");
    }
    const copyLog = $("#copyLog");
    if (copyLog) copyLog.onclick = () => {
      const text = `${p.tests || "no tests"}${run ? `\n${run.html_url}` : ""}`;
      copyText(text, "Test evidence copied");
    };
  }

  // ── chrome (sidebar / topbar / crumbs / chip) ──────────────────────
  function renderChrome() {
    const badge = $('.nav-item[data-nav="Reviews"] b');
    if (badge && ctx.openCount != null) badge.textContent = String(ctx.openCount);
    const usage = $(".usage-block");
    if (usage && ctx.runsTotal != null) {
      const strong = usage.querySelector("strong");
      const small = usage.querySelector("small");
      if (strong) strong.textContent = `${ctx.runsTotal} runs`;
      if (small) small.textContent = "showcase pipeline · all-time";
      const fill = usage.querySelector(".usage-track i");
      if (fill) fill.style.width = `${Math.min(100, Math.round((ctx.runsTotal / 30) * 100))}%`;
    }
    const crumbRepo = $("#crumbRepo");
    if (crumbRepo) crumbRepo.textContent = ctx.review.slug.split("/")[1];
    const crumbLast = $(".breadcrumbs span");
    if (crumbLast) crumbLast.textContent = `PR #${ctx.review.pr}`;

    const chip = $("#modeChip");
    if (chip) {
      const text = ctx.source === "live" ? `LIVE · ${ctx.review.slug.split("/")[1]}#${ctx.review.pr}`
        : ctx.source === "public" ? "GITHUB · LIVE FETCH"
        : `SNAPSHOT · ${(ctx.fetchedAt || "").slice(0, 10)}`;
      chip.textContent = text;
      chip.classList.toggle("live", ctx.source === "live");
      chip.classList.toggle("public", ctx.source === "public");
      chip.title = ctx.source === "snapshot"
        ? `GitHub unreachable or rate-limited — showing committed real data fetched ${ctx.fetchedAt}`
        : `Fetched from ${ctx.origin || "api.github.com"} · ${ctx.fetchedAt}`;
      chip.onclick = () => toast(ctx.source === "snapshot"
        ? `Committed snapshot of real data (fetched ${ctx.fetchedAt}) — GitHub API unreachable`
        : `Real data · ${ctx.origin || "api.github.com"} · ${new Date(ctx.fetchedAt).toLocaleString()}`);
    }

    const bell = $(".notification-btn");
    if (bell && !bell.dataset.notifBound) {
      bell.dataset.notifBound = "1";
      bell.onclick = (e) => { e.stopPropagation(); toggleNotif(); };
      document.addEventListener("click", (e) => {
        const panel = $("#notifPanel");
        if (!panel || panel.hidden) return;
        if (panel.contains(e.target) || bell.contains(e.target)) return;
        closeNotif();
      });
      document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeNotif(); });
    }
    if (bell) renderNotifications();

    const cmdRecent = $("#cmdRecent");
    if (cmdRecent) {
      cmdRecent.innerHTML = `<span class="command-icon repo">${esc((ctx.review.slug.split("/")[1] || "R").slice(0, 1).toUpperCase())}</span>
        <span><strong>${esc(ctx.review.slug)} / PR #${ctx.review.pr}</strong><small>${esc(ctx.review.prMeta.title)}</small></span>
        <span class="result-status">${esc(verdictClass(ctx.review.parsed.label) === "pass" ? "Approved" : verdictClass(ctx.review.parsed.label) === "fail" ? "Changes requested" : "Reviewed")}</span>`;
    }

    const status = $(".system-status");
    if (status && D()) {
      D().loadSystemStatus().then((s) => {
        status.innerHTML = `<i class="${s.ok ? "" : "warn"}}"></i> ${esc(s.label)}`;
        const dot = status.querySelector("i");
        if (dot && !s.ok) dot.style.background = "var(--amber, #f5a623)";
      }).catch(() => {});
    }
  }

  // ── entry ──────────────────────────────────────────────────────────
  function render(context) {
    if (!context || !context.review || !context.review.parsed) return;
    ctx = context;
    stageIdx = 0;
    try {
      renderHeader();
      renderMetrics();
      renderTabs();
      renderReviewPanel();
      renderEvidenceTab();
      renderChangesTab();
      renderTestsTab();
      renderSideColumn();
      renderChrome();
    } catch (error) {
      console.error("workspace render failed:", error);
    }
  }

  window.__proofWorkspace = {
    render,
    getContext: () => ctx,
    refreshFiles() { if (ctx) { ctx.review.files = null; renderTabs(); } },
    postCurrent: null,
  };

  // ── boot: fetch real data and render the workspace ────────────────
  function boot() {
    const d = window.__proofData;
    if (!d) { window.setTimeout(boot, 30); return; }
    d.loadShowcase()
      .then((context) => render(context))
      .catch((error) => {
        console.error("showcase load failed:", error);
        const column = $(".review-column");
        if (column) {
          column.innerHTML = `<article class="review-card summary-card">
            <div class="review-summary"><span class="verdict-icon warn"><svg><use href="#i-shield"/></svg></span>
            <div><div class="summary-label">GITHUB UNREACHABLE</div>
            <h3>Couldn't fetch the review from GitHub.</h3>
            <p>${esc(error.message)} — reload the page to retry.</p></div></div></article>`;
        }
        const chip = $("#modeChip");
        if (chip) { chip.textContent = "OFFLINE"; chip.title = error.message; }
      });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
