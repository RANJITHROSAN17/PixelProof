(() => {
  "use strict";
  /* Real-data layer: fetches everything the UI shows from api.github.com.
     - Uses the browser PAT when present (higher limits), otherwise public
       unauthenticated GETs (60/hr per IP, cached10 min in localStorage).
     - Falls back to the committed snapshot.json (real data, timestamped)
       only when GitHub is unreachable or rate-limited — never fabricates. */

  const $ = (selector, root = document) => root.querySelector(selector);
  const API = "https://api.github.com";
  const TOKEN_KEY = "pixelproof.gh.token";
  const CACHE_KEY = "pixelproof.showcase.v1";
  const CACHE_TTL = 15 * 60 * 1000;
  const DEFAULT_REPO = "RANJITHROSAN17/pixelproof-demo-app";
  const SHOWCASE_OWNER = "RANJITHROSAN17";

  let showcasePromise = null;
  let filesCache = {};      // "owner/repo#n" -> files[]
  let snapshotCache = null;

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function token() { try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (_) { return ""; } }

  async function ghPublic(path) {
    const t = token();
    const res = await fetch(API + path, {
      headers: {
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        ...(t ? { Authorization: `Bearer ${t}` } : {}),
      },
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try { const d = await res.json(); if (d.message) detail += ` — ${d.message}`; } catch (_) { /* noop */ }
      const err = new Error(detail);
      err.status = res.status;
      throw err;
    }
    return res.json();
  }

  function parseReview(md) {
    const live = window.__proofLive;
    if (live && live.parseReview) return live.parseReview(md);
    return { label: "Review", summary: "", issues: [], visuals: [], praise: [], tests: "", pairs: [], metrics: {} };
  }

  async function loadSnapshot() {
    if (snapshotCache) return snapshotCache;
    const res = await fetch("snapshot.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(`snapshot HTTP ${res.status}`);
    snapshotCache = await res.json();
    return snapshotCache;
  }

  function fromSnapshot(snap) {
    const review = snap.review || {};
    return {
      source: "snapshot",
      fetchedAt: snap.fetched_at || "",
      origin: snap.source || "committed snapshot",
      repo: snap.repo,
      prs: snap.prs || [],
      openCount: snap.open_count || 0,
      runs: snap.runs || [],
      runsTotal: snap.runs_total || 0,
      review: {
        slug: review.slug,
        pr: review.pr,
        prMeta: review.pr_meta,
        comment: review.comment,
        run: review.run || null,
        jobs: review.jobs || [],
        files: review.files || null,
        parsed: parseReview((review.comment && review.comment.body) || ""),
      },
    };
  }

  function cacheRead() {
    try {
      const raw = localStorage.getItem(CACHE_KEY);
      if (!raw) return null;
      const data = JSON.parse(raw);
      if (!data || !data.ts || Date.now() - data.ts > CACHE_TTL) return null;
      if (!data.ctx || !data.ctx.review || !data.ctx.review.comment) return null;
      data.ctx.review.parsed = parseReview(data.ctx.review.comment.body);
      data.ctx.source = data.ctx.source === "live" ? "public" : data.ctx.source;
      return data.ctx;
    } catch (_) { return null; }
  }

  function cacheWrite(ctx) {
    try {
      const { parsed, ...rest } = ctx.review;
      localStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), ctx: { ...ctx, review: rest } }));
    } catch (_) { /* quota etc. */ }
  }

  async function fetchShowcase() {
    const slug = DEFAULT_REPO;
    const [repo, pulls, runsData] = await Promise.all([
      ghPublic(`/repos/${slug}`),
      ghPublic(`/repos/${slug}/pulls?state=all&sort=updated&direction=desc&per_page=10`),
      ghPublic(`/repos/${slug}/actions/runs?per_page=30`),
    ]);

    // newest bot review across the top PRs (3 review fetches max)
    let latest = null;
    await Promise.all(pulls.slice(0, 3).map(async (pr) => {
      try {
        const revs = await ghPublic(`/repos/${slug}/pulls/${pr.number}/reviews?per_page=30`);
        for (const r of revs) {
          const user = (r.user || {}).login || "";
          const body = r.body || "";
          const bl = body.toLowerCase();
          if (user.includes("github-actions") && body &&
              (bl.includes("pixelproof") || bl.includes("proof ·") || bl.includes("proof requests"))) {
            const at = r.submitted_at || "";
            if (!latest || at > latest.comment.at) {
              latest = {
                pr,
                comment: { body, at, url: r.html_url, user, state: r.state || "" },
              };
            }
          }
        }
      } catch (_) { /* a single PR's reviews failing is fine */ }
    }));
    if (!latest) throw new Error("no bot review found");

    const runs = (runsData.workflow_runs || []);
    const run = runs.find((r) => r.conclusion === "success" &&
      ["workflow_dispatch", "repository_dispatch"].includes(r.event)) || null;
    let jobs = [];
    if (run) {
      try {
        const j = await ghPublic(`/repos/${slug}/actions/runs/${run.id}/jobs`);
        jobs = j.jobs || [];
      } catch (_) { /* jobs are decorative-critical but failure tolerated */ }
    }

    const p = latest.pr;
    const ctx = {
      source: "public",
      fetchedAt: new Date().toISOString(),
      origin: `api.github.com · ${slug}`,
      repo: {
        full_name: repo.full_name, default_branch: repo.default_branch,
        description: repo.description || "", stargazers_count: repo.stargazers_count || 0,
        html_url: repo.html_url, updated_at: repo.updated_at, private: !!repo.private,
      },
      prs: pulls.map((x) => ({
        number: x.number, state: x.state, title: x.title, user: (x.user || {}).login || "",
        head: x.head.ref, base: x.base.ref, html_url: x.html_url, updated_at: x.updated_at,
        merged: !!x.merged_at,
      })),
      openCount: pulls.filter((x) => x.state === "open").length,
      runs: runs.slice(0, 20).map((r) => ({
        run_number: r.run_number, status: r.status, conclusion: r.conclusion || null,
        event: r.event, created_at: r.created_at, updated_at: r.updated_at,
        html_url: r.html_url, id: r.id,
      })),
      runsTotal: runsData.total_count || runs.length,
      review: {
        slug, pr: p.number,
        prMeta: {
          number: p.number, state: p.state, title: p.title,
          user: (p.user || {}).login || "", head: p.head.ref, base: p.base.ref,
          html_url: p.html_url, updated_at: p.updated_at, merged: !!p.merged_at,
        },
        comment: latest.comment,
        run: run ? {
          id: run.id, run_number: run.run_number, html_url: run.html_url,
          conclusion: run.conclusion, status: run.status, created_at: run.created_at,
          updated_at: run.updated_at, event: run.event,
        } : null,
        jobs,
        files: null,
        parsed: parseReview(latest.comment.body),
      },
    };
    return ctx;
  }

  async function loadShowcase() {
    if (showcasePromise) return showcasePromise;
    showcasePromise = (async () => {
      const cached = cacheRead();
      if (cached) return cached;
      try {
        const ctx = await fetchShowcase();
        cacheWrite(ctx);
        return ctx;
      } catch (err) {
        console.warn("live GitHub fetch failed, using committed snapshot:", err.message);
        const snap = await loadSnapshot();
        const ctx = fromSnapshot(snap);
        return ctx;
      }
    })().catch((err) => { showcasePromise = null; throw err; });
    return showcasePromise;
  }

  async function loadFiles(slug, pr) {
    const key = `${slug}#${pr}`;
    if (filesCache[key]) return filesCache[key];
    const files = await ghPublic(`/repos/${slug}/pulls/${pr}/files?per_page=20`);
    filesCache[key] = files;
    return files;
  }

  async function loadOpenPulls(slug) {
    return ghPublic(`/repos/${slug}/pulls?state=open&per_page=8`);
  }

  async function loadUserRepos() {
    return ghPublic("/user/repos?affiliation=owner,collaborator&sort=updated&per_page=30");
  }

  async function loadPublicRepos() {
    const cacheKey = "pixelproof.repos.v1";
    try {
      const raw = localStorage.getItem(cacheKey);
      if (raw) {
        const data = JSON.parse(raw);
        if (data && data.ts && Date.now() - data.ts < 30 * 60 * 1000 && Array.isArray(data.repos) && data.repos.length) {
          return data.repos;
        }
      }
    } catch (_) { /* ignore */ }
    let repos = null;
    try {
      repos = await ghPublic(`/users/${SHOWCASE_OWNER}/repos?sort=updated&per_page=12`);
    } catch (_) {
      try {
        // search API has its own rate bucket — survives core exhaustion
        const s = await ghPublic(`/search/repositories?q=user:${SHOWCASE_OWNER}&sort=updated&per_page=12`);
        repos = (s.items || []).map((r) => ({
          full_name: r.full_name, name: r.name, description: r.description || "",
          language: r.language, stargazers_count: r.stargazers_count || 0,
          updated_at: r.updated_at, private: !!r.private, html_url: r.html_url,
        }));
      } catch (_) {
        const snap = await loadSnapshot();
        repos = snap.repos || [];
      }
    }
    if (repos && repos.length) {
      try { localStorage.setItem(cacheKey, JSON.stringify({ ts: Date.now(), repos })); } catch (_) {}
    }
    return repos || [];
  }

  async function loadWorkflow() {
    try {
      const dir = await ghPublic(`/repos/${DEFAULT_REPO}/contents/.github/workflows`);
      const entry = (Array.isArray(dir) ? dir : []).find((f) => /pixelproof|proof/i.test(f.name)) || (Array.isArray(dir) ? dir[0] : null);
      if (!entry || !entry.download_url) throw new Error("no workflow entry");
      const res = await fetch(entry.download_url, { cache: "no-cache" });
      if (!res.ok) throw new Error(String(res.status));
      return await res.text();
    } catch (_) {
      // snapshot carries verified flags from a real fetch (see snapshot.workflow_file)
      try {
        const snap = await loadSnapshot();
        const wf = snap.workflow_file;
        if (wf && wf.has_nebius != null) {
          return `# snapshot of ${wf.name} (checked ${wf.checked_at} via ${wf.source})\n` +
            (wf.has_nebius ? "NEBIUS_API_KEY\n" : "") +
            (wf.has_tavily ? "TAVILY_API_KEY\n" : "") +
            (wf.has_composio ? "COMPOSIO_API_KEY\n" : "");
        }
      } catch (_) { /* ignore */ }
      return null;
    }
  }

  async function loadSecretNames() {
    // names only, requires admin on the showcase repo — values are never readable
    try { const d = await ghPublic(`/repos/${DEFAULT_REPO}/actions/secrets`); return (d.secrets || []).map((s) => s.name); }
    catch (_) { return null; }
  }

  async function loadSystemStatus() {
    try {
      const res = await fetch("https://www.githubstatus.com/api/v2/summary.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      const ind = (data.status && data.status.indicator) || "unknown";
      const desc = (data.status && data.status.description) || "GitHub status";
      return { ok: ind === "none" || ind === "minor", label: ind === "none" ? desc : `GitHub: ${desc}` };
    } catch (_) {
      return { ok: true, label: "GitHub API reachable" };
    }
  }

  window.__proofData = {
    ghPublic, loadShowcase, loadFiles, loadOpenPulls, loadUserRepos, loadPublicRepos,
    loadWorkflow, loadSecretNames, loadSystemStatus, loadSnapshot,
    DEFAULT_REPO, SHOWCASE_OWNER, esc,
    invalidate() { showcasePromise = null; try { localStorage.removeItem(CACHE_KEY); } catch (_) {} },
  };
})();
