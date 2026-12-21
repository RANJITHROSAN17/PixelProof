# PixelProof — icon & control → backend map

Every icon and control on the screen, what handles it in code, and which real
backend it touches. No control is decorative: each one either calls
`api.github.com`, navigates to a real GitHub URL, mutates local UI state
(tabs, panes, clipboard), or opens a modal that does.

Legend — **BE** = backend effect. "public" = unauthenticated `GET` (no token);
"token" = requires the browser PAT (localStorage `pixelproof.gh.token`, sent
only to `api.github.com`); "Actions" = GitHub Actions workflow dispatch.

---

## 1. Sprite icons (`index.html` `<symbol>`s)

| Icon | Used on | Handler | BE |
|---|---|---|---|
| `i-grid` | sidebar Overview | `app.js showView("Overview")` → `views.js renderOverview` | public `GET /repos/{showcase}` + reviews (via `data.js loadShowcase`) |
| `i-review` | sidebar Reviews | `app.js showView("Reviews")` | — (renders cached workspace context) |
| `i-repo` | sidebar Repositories; repo rows | `views.js loadRepositories` | public `GET /users/{owner}/repos` → fallback `GET /search/repositories` → fallback `snapshot.json`; connected: token `GET /user/repos` |
| `i-chart` | sidebar Metrics; guardrail card | `views.js loadMetrics` | public/token `GET /repos/{showcase}/actions/runs` |
| `i-shield` | sidebar Guardrails; verdict-warn; run-note; method note | `showView("Guardrails")` (static docs + per-card source links) | links to real `src/proof/*.py` on GitHub |
| `i-plug` | sidebar Integrations | `views.js renderIntegrations` | token `GET /repos/{showcase}/actions/secrets` (names only) + workflow fetch (public) |
| `i-search` | topbar command trigger; command input; repo filter; repo rows | `app.js openCommand` / `views.js filter` | command palette items open real views/URLs |
| `i-bell` | topbar notifications | `workspace.js renderChrome` → `bell.onclick` | opens the **real posted review comment** on GitHub (`comment.html_url`) |
| `i-chevron` | breadcrumbs, branch chip, file rows, run link, popover, switcher | routing + collapse toggles | file-row toggle renders fetched patches (`GET /pulls/{n}/files`) |
| `i-branch` | PR header branch chip | static display of `prMeta.head` | data from `GET /repos/{slug}/pulls/{n}` |
| `i-refresh` | Re-run review button | `workspace.js renderHeader` → `rerun.onclick` → `live.startFromUrl` | prefills `#prUrl` with the real PR; **Actions** dispatch (token) |
| `i-share` | Share button | `workspace.js` → clipboard | copies the **real PR URL** (`prMeta.html_url`) |
| `i-check` / `i-x` | verdict, decisions, status badge, toasts, pipeline steps | verdict rendering + `data-decision` select | decision post → token `POST /repos/{slug}/pulls/{n}/reviews` |
| `i-comment` | neutral verdict icon; Comment decision | same as above | same as above (`event: COMMENT`) |
| `i-eye` | visual evidence; evidence map; viewport "pair" buttons | `workspace.js bindStage` | swaps `<img>` to the review's real screenshot URLs; lightbox |
| `i-code` | root cause; code tab; evidence map | `renderChangesTab` | `GET /repos/{slug}/pulls/{n}/files` (patches rendered live) |
| `i-terminal` | tests; evidence map; command "runs" | `renderTestsTab`; command opens Actions tab | run log link `run.html_url` |
| `i-mobile` / `i-monitor` | viewport pair buttons; evidence table | `workspace.js` pair switching | pair images from the posted review body |
| `i-expand` | expand evidence | `bindStage` → lightbox | shows the same real pair images |
| `i-copy` | copy evidence / patch / log | `workspace.js` clipboard handlers | copies real PR URL, real unified patch, real tests text + run URL |
| `i-filter` | guardrail card (decorative inside static docs) | — | doc illustration only (card itself links real source) |
| `i-menu` | mobile hamburger | `app.js` drawer open | — (local UI) |
| `i-plus` | floating "New review" | `app.js openReviewModal` | modal → `live.startFromUrl` → **Actions** dispatch (token) |
| `i-github` | kicker, connect, post, source link, integrations | connect flow / real github.com links | token `GET /user` verify; `POST /pulls/{n}/reviews` |
| `i-spark` | model usage; command "new"; Nebius card | metrics render; open modal; docs link | Nebius card shows proof.yml/secret verification |
| `i-clock` | loading badge; test duration | `renderTestsTab` | duration computed from run `created_at→updated_at` |
| `i-help` | (reserved, unused) | — | — |
| `i-more` | account row | `app.js accountBtn` → `live.openConnect` | opens connect modal (token `GET /user`) |
| `i-x` | close sidebar/modal/lightbox | `app.js` | — (local UI) |

## 2. Topbar

| Control | Handler | BE |
|---|---|---|
| Mode chip (`#modeChip`) | `workspace.js renderChrome` click | toast states the **real source** (live / public fetch / snapshot + timestamp) |
| Connect GitHub (`#connectBtn`) | `live.js openConnect` | token `GET /user`; token stored in localStorage only |
| Command trigger (`#commandTrigger`) | `app.js openCommand` | ⌘K; items → real actions (below) |
| System status (`.system-status`) | `workspace.js` | `GET https://www.githubstatus.com/api/v2/summary.json` (fallback: reachability of api.github.com) |
| Bell | `workspace.js` | opens the real review comment URL |
| Mini avatar | `app.js` → connect modal | token `GET /user` |

## 3. Sidebar

| Control | Handler | BE |
|---|---|---|
| Workspace switcher → *PixelProof showcase* | `views.js` | shows Reviews (showcase context) |
| Workspace switcher → *Your GitHub* | `views.js` | connected → Repositories; else connect modal |
| Reviews badge `<b>` | `workspace.js` | real open-PR count (`prs` from showcase fetch) |
| Integrations badge `<em>3</em>` | static | = three integration cards (GitHub/Nebius/Tavily) |
| Pipeline-runs usage block | `workspace.js` | real `total_count` of workflow runs |
| Source on GitHub | static link | → github.com/RANJITHROSAN17/PixelProof |
| Account row (more) | `app.js` | connect modal (shows `@user` + disconnect when connected) |

## 4. Review workspace (`#reviews`)

| Control | Handler | BE |
|---|---|---|
| Breadcrumbs | `app.js` routing; `#crumbRepo`/span filled from context | real repo + PR number |
| Share | `workspace.js` | clipboard ← real PR URL |
| Re-run review | `workspace.js` → `live.startFromUrl` | prefill real PR → connect gate (no token) → **Actions** dispatch + 3s polling `GET /actions/runs` + `GET …/jobs` |
| Metric cards ×4 | `workspace.js renderMetrics` | parsed from the real review body (pct, tests, issues, cost line) |
| Tabs ×4 | `app.js openTab` | changes tab lazy-loads `GET /pulls/{n}/files` |
| Verdict/summary/issues/praise | `workspace.js` | parsed (`live.js parseReview`) from the real bot review comment |
| Viewport pair buttons | `workspace.js bindStage` | real BASE/HEAD screenshot URLs embedded in the review |
| Split / Overlay + range slider | `workspace.js` | local rendering of real images |
| Expand (lightbox) | `workspace.js` | real images, Esc/click closes |
| Copy evidence / patch / log | `workspace.js` | real PR URL / real patch / real tests text + run URL |
| Pipeline card + steps | `workspace.js renderSideColumn` | run + job steps from `GET /actions/runs/{id}/jobs` |
| View raw run log (`#runLogBtn`) | `workspace.js` | opens `run.html_url` (real Actions log) |
| Evidence map signals | `workspace.js` | derived from parsed review (visuals/tests/code/advisories) |
| Decision radios + note + Post | `workspace.js bindDecision` | no token → connect gate; token → `POST /repos/{slug}/pulls/{n}/reviews` (real GitHub review, attributed to you) |

## 5. Command palette

| Item | Effect | BE |
|---|---|---|
| Run a new review | opens modal | → Actions dispatch path |
| Re-run current review | `#rerunBtn` click | Actions dispatch path |
| Open visual evidence | jumps to pair | real images |
| CURRENT (filled at runtime) | shows `slug#PR` + real title + verdict | context from showcase fetch |
| Open pipeline runs on GitHub | new tab | github.com/…/actions |

## 6. Views

| View | BE |
|---|---|
| Overview | workspace context (real review, cost, visual change, evidence count, runs total) |
| Repositories | public `/users/{owner}/repos` → `/search/repositories` → `snapshot.repos`; connected `/user/repos`; **Review a PR** → `/repos/{slug}/pulls?state=open` picker → prefills modal (dispatch still requires token) |
| Metrics | `/repos/{showcase}/actions/runs` (runs, success rate, avg duration, PR counts, last-runs bars) |
| Guardrails | static product docs, each card links the **real enforcing source file** on GitHub |
| Integrations | GitHub: connection state; Nebius/Tavily: workflow file mention + Actions secret **names** (when admin) + links to proof.yml/docs |

## 7. Modals

| Modal/control | BE |
|---|---|
| New review (`#prUrl`, default = open PR) | parse → connect gate → workflow lookup `GET /actions/workflows` → `POST …/workflows/{id}/dispatches` → poll → parse posted review → re-render workspace |
| Connect PAT | `GET /user` verify; token localStorage-only; `proof:auth` event re-renders views |
| Lightbox | real pair images |

## 8. Honest fallbacks (when GitHub is unreachable / rate-limited)

`snapshot.json` is a committed, timestamped capture of **real** API responses
(review comment, PR metadata, run + jobs, files, run list, repo list,
workflow-secret flags). The UI labels itself `SNAPSHOT · <date>` — it never
presents fabricated numbers. Core-API exhaustion (60/hr unauth) → workspace and
metrics render the snapshot; repositories additionally try the search API
(separate quota) before falling back.

## 9. Composio notification (added with COMPOSIO_API_KEY)

| Control / step | Handler | BE |
|---|---|---|
| Integrations → *Composio · notifications* card | `views.js renderIntegrations` | status from `GET /repos/{showcase}/actions/secrets` (name `COMPOSIO_API_KEY`, admin token) or workflow-file mention; links to proof.yml + app.composio.dev |
| Workflow step `if [ -n "$COMPOSIO_API_KEY" ]; then pip install composio; fi` | `.github/workflows/proof.yml`, demo-app `pixelproof.yml` | installs the optional SDK only when the secret exists |
| `proof notify` path in `orchestrator.review_worktrees` | `src/proof/notify.notify_review` | `composio.tools.execute(action, user_id=pixelproof, …)` → e.g. `SLACK_SEND_MESSAGE` with verdict + PR link. Statuses: **sent** / **skipped** (no key, no package, or no connected account — honest, run log line `Composio notify: …`) / **failed** (real error, run continues). Key: Actions secret only, never in the browser. |
