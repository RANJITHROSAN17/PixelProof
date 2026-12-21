"""The Proof pipeline: clone → diff → sandbox tests → screenshots →
pixel-measure → Nemotron VL review → markdown → (optional) GitHub post.

Every run writes its evidence to runs/<run_id>/ so the dashboard can
show real artifacts, and every step logs verbosely — a judge watching
the terminal sees the agent working.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .capture import CaptureReport, capture_pairs
from .config import Settings
from .github import (
    STATUS_CONTEXT,
    make_run_id,
    post_commit_status,
    post_review,
    push_artifacts,
)
from .nebius import NebiusClient
from .repo import (
    clone_repo,
    compute_diff,
    gh_get_pr,
    local_shas,
    make_worktrees,
)
from .review import render_markdown, run_review, save_review
from .sandbox import ProofConfig, make_executor

Log = Callable[[str], None]


def _default_log(msg: str) -> None:
    print(f"[proof] {msg}", flush=True)


@dataclass
class RunOutcome:
    run_id: str
    run_dir: Path
    verdict: str
    markdown: str
    review_url: str
    usage_line: str
    capture: CaptureReport
    review: dict = field(default_factory=dict)
    page: Path | None = None  # runs/<id>/index.html dashboard


def _stage(log: Log, i: int, total: int, msg: str) -> None:
    log(f"{i}/{total} {msg}")


# ---------------------------------------------------------------------- #
def review_worktrees(
    settings: Settings,
    repo_dir: Path,
    base_sha: str,
    head_sha: str,
    base_wt: Path,
    head_wt: Path,
    pr_title: str,
    pr_body: str,
    run_dir: Path,
    log: Log = _default_log,
    post: bool = False,
    owner: str = "",
    repo: str = "",
    number: int = 0,
    neb: NebiusClient | None = None,
    base_label: str = "",
    head_label: str = "",
) -> RunOutcome:
    """Core pipeline over two prepared checkouts (shared by PR & local).

    Injection points (tests / future transports):
      neb  — a NebiusClient (or fake with .review()/.usage) for offline tests
    """
    if neb is None:
        settings.require_nebius()
    TOTAL = 6
    run_dir.mkdir(parents=True, exist_ok=True)

    _stage(log, 1, TOTAL, "computing diff …")
    diff = compute_diff(repo_dir, base_sha, head_sha)
    (run_dir / "diff.patch").write_text(diff.patch, encoding="utf-8")
    log(
        f"changed files: {len(diff.files)} "
        f"({sum(f['add'] for f in diff.files)}+ / "
        f"{sum(f['del'] for f in diff.files)}-)"
    )

    _stage(log, 2, TOTAL, "installing + testing HEAD …")
    cfg = ProofConfig.load(head_wt)
    executor = make_executor(settings, head_wt)
    try:
        test_result = executor.run_script(_install_test_script(cfg))
    finally:
        executor.cleanup()
    (run_dir / "tests.log").write_text(test_result.log, encoding="utf-8")
    log(
        f"tests {'PASSED' if test_result.ok else 'FAILED'} "
        f"(exit {test_result.exit_code}, {test_result.duration_s:.0f}s)"
    )

    _stage(log, 3, TOTAL, "capturing + measuring before/after screenshots …")
    capture = capture_pairs(
        base_wt,
        head_wt,
        cfg,
        run_dir,
        executor_factory=lambda wt: make_executor(settings, wt),
    )
    if capture.pairs:
        measured = ", ".join(
            f"{p.route}·{p.viewport} {p.stats.pct:.1f}%"
            if p.stats
            else f"{p.route}·{p.viewport} ?"
            for p in capture.pairs
        )
        log(f"{len(capture.pairs)} pair(s) above noise floor → {measured}")
    else:
        log(f"screenshots skipped — {capture.skipped_reason}")

    # dependency advisory evidence (Tavily) — best-effort, never blocks
    advisories_text = ""
    adv_report = None
    if settings.tavily_api_key:
        _stage(log, 4, TOTAL, "checking changed dependencies via Tavily …")
        try:
            import json as _aj

            from .advisories import advisories_to_prompt, fetch_advisories

            adv_report = fetch_advisories(diff.patch, settings.tavily_api_key)
            advisories_text = advisories_to_prompt(adv_report)
            (run_dir / "advisories.json").write_text(
                _aj.dumps(
                    {
                        "skipped_reason": adv_report.skipped_reason,
                        "deps_checked": adv_report.deps_checked,
                        "findings": [f.to_dict() for f in adv_report.findings],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            if adv_report.findings:
                log(f"Tavily: {len(adv_report.findings)} advisory finding(s)")
            else:
                log(f"Tavily: {adv_report.skipped_reason or 'no findings'}")
        except Exception as e:  # noqa: BLE001
            log(f"WARN: Tavily step failed ({e}) — continuing")
            advisories_text = ""
            adv_report = None

    _stage(
        log, 5, TOTAL,
        "reviewing with Nemotron 3.5 Super VL on Nebius Token Factory …",
    )
    if neb is None:
        neb = NebiusClient(
            api_key=settings.nebius_api_key,
            base_url=settings.nebius_base_url,
            model=settings.nebius_model,
        )
    result = run_review(
        neb, pr_title, pr_body, diff, test_result.log, test_result.ok,
        capture, advisories_text=advisories_text,
    )
    if adv_report is not None and adv_report.findings:
        result["dependency_advisories"] = [
            f.to_dict() for f in adv_report.findings
        ]
    usage_line = neb.usage.line()
    log(f"model: {usage_line}")

    markdown = render_markdown(result, usage_line=usage_line)
    save_review(run_dir, result, markdown)

    # meta.json + self-contained dashboard page (served by `proof view`)
    import json as _json
    import time as _time
    meta = {
        "run_id": run_dir.name,
        "created_at": _time.strftime("%Y-%m-%d %H:%M:%S"),
        "title": pr_title,
        "base_label": base_label,
        "head_label": head_label,
        "base_sha": base_sha,
        "head_sha": head_sha,
        "tests": {
            "ok": test_result.ok,
            "exit_code": test_result.exit_code,
            "duration_s": round(test_result.duration_s, 1),
        },
        "diff": {
            "files": diff.files,
            "add": sum(f["add"] for f in diff.files),
            "del": sum(f["del"] for f in diff.files),
            "truncated": diff.truncated,
        },
        "capture": {
            "pairs": [
                {
                    "route": pr_.route,
                    "viewport": pr_.viewport,
                    "base": str(pr_.base.relative_to(run_dir)),
                    "head": str(pr_.head.relative_to(run_dir)),
                    "ratio": pr_.stats.ratio if pr_.stats else None,
                    "stats_line": pr_.stats.line() if pr_.stats else "",
                }
                for pr_ in capture.pairs
            ],
            "unchanged": len(capture.unchanged),
            "skipped_reason": capture.skipped_reason,
        },
        "usage": neb.usage.to_dict(),
    }
    (run_dir / "meta.json").write_text(
        _json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    try:
        from .viewer import write_run_page

        write_run_page(run_dir)
    except Exception as e:  # noqa: BLE001 — dashboard is best-effort
        log(f"WARN: dashboard render failed ({e})")

    _stage(log, 6, TOTAL, "publishing …")
    review_url = ""
    if post and owner and repo and number:
        settings.require_github()
        run_id = run_dir.name
        try:
            urls = push_artifacts(settings, owner, repo, capture.images, run_id)
            if urls and capture.pairs:
                embed = ["\n#### Evidence screenshots (BASE → HEAD)\n"]
                for p in capture.pairs:
                    embed.append(f"**{p.route} · {p.viewport}**"
                                 + (f" — {p.stats.line()}" if p.stats else ""))
                    if p.base in urls:
                        embed.append(f"![base]({urls[p.base]})")
                    if p.head in urls:
                        embed.append(f"![head]({urls[p.head]})")
                    embed.append("")
                markdown += "\n".join(embed)
                save_review(run_dir, result, markdown)
            elif not capture.pairs:
                # honest fallback: never publish a review that silently omits visuals
                reason = capture.skipped_reason or "capture produced no screenshot pairs"
                markdown += (
                    "\n#### Evidence screenshots (BASE → HEAD)\n"
                    f"- ⚠️ **Not captured this run** — {reason}. "
                    "Re-run the review to build viewport diffs; the code, test and "
                    "advisory evidence above is unaffected.\n"
                )
                save_review(run_dir, result, markdown)
            else:
                markdown += (
                    "\n#### Evidence screenshots (BASE → HEAD)\n"
                    "- ⚠️ Screenshots were captured, but the artifact upload to "
                    "`proof-artifacts` failed — see the run log and re-run.\n"
                )
                save_review(run_dir, result, markdown)
            review_url = post_review(
                settings, owner, repo, number,
                markdown, str(result.get("verdict", "comment")).lower(),
            )
            log(f"posted review → {review_url}")
            # Enforceable verdict: push proof/visual-review on the head
            # commit so branch protection can require it (best-effort).
            issues_l = result.get("issues")
            visual_l = result.get("visual_regressions")
            status_desc = post_commit_status(
                settings, owner, repo, head_sha,
                str(result.get("verdict", "comment")).lower(),
                issues=len(issues_l) if isinstance(issues_l, list) else 0,
                visual=len(visual_l) if isinstance(visual_l, list) else 0,
                cost_usd=neb.usage.cost_usd,
                target_url=review_url,
            )
            log(
                f"status {STATUS_CONTEXT} → {status_desc}"
                if status_desc
                else "WARN: proof status not posted (best-effort)"
            )
        except Exception as e:  # noqa: BLE001 — posting must not kill the run
            log(f"WARN: could not post to GitHub ({e}); review saved locally")

    if review_url:
        # Optional Composio notification — server-side only, honest skip/fail.
        try:
            from .notify import notify_review

            issues = result.get("issues") if isinstance(result.get("issues"), list) else None
            notice = notify_review(
                f"{owner}/{repo}", number,
                str(result.get("verdict", "comment")).lower(),
                review_url=review_url,
                issues=len(issues) if issues else None,
            )
            log(f"Composio notify: {notice['status']} — {notice['reason']}")
        except Exception as e:  # noqa: BLE001 — notify must never kill the run
            log(f"WARN: Composio notify failed ({e})")

        # Opt-in follow-up (PROOF_FOLLOWUP_ISSUE=1): turn request_changes
        # findings into a tracked GitHub issue via Composio's GitHub toolkit.
        try:
            from .notify import create_followup_issue

            follow = create_followup_issue(
                f"{owner}/{repo}", number,
                str(result.get("verdict", "comment")).lower(),
                review_url=review_url,
                findings=issues if isinstance(issues, list) else [],
            )
            log(f"Composio follow-up issue: {follow['status']} — {follow['reason']}")
        except Exception as e:  # noqa: BLE001 — follow-up must never kill the run
            log(f"WARN: follow-up issue failed ({e})")

    return RunOutcome(
        run_id=run_dir.name,
        run_dir=run_dir,
        verdict=str(result.get("verdict", "comment")),
        markdown=markdown,
        review_url=review_url,
        usage_line=usage_line,
        capture=capture,
        review=result,
        page=(run_dir / "index.html") if (run_dir / "index.html").exists() else None,
    )


def _install_test_script(cfg: ProofConfig) -> str:
    parts = ["set -o pipefail"]
    if cfg.install:
        parts.append(f"echo '▶ install'; {cfg.install}")
    else:
        parts.append("echo '▶ no install step configured'")
    if cfg.test:
        parts.append(f"echo '▶ test'; {cfg.test}")
    else:
        parts.append("echo '▶ no test step configured'")
    return "\n".join(parts)


# ---------------------------------------------------------------------- #
def review_pr(
    settings: Settings,
    owner: str,
    repo: str,
    number: int,
    runs_root: Path | None = None,
    post: bool = True,
    log: Log = _default_log,
    neb: NebiusClient | None = None,
) -> RunOutcome:
    settings.require_github()
    run_id = make_run_id()
    runs_root = (runs_root or Path("runs")).resolve()
    run_dir = runs_root / run_id

    _stage(log, 0, 5, f"fetching {owner}/{repo}#{number} …")
    pr = gh_get_pr(owner, repo, number, settings.github_token)
    log(
        f'"{pr.title}"  {pr.base_ref}({pr.base_sha[:7]}) '
        f"← {pr.head_ref}({pr.head_sha[:7]})"
    )

    # ignore_cleanup_errors: a stray permission hiccup while deleting the
    # clone (e.g. root-owned files left by an executor) must never turn an
    # already-posted, successful review into a failed run.
    with tempfile.TemporaryDirectory(prefix="proof-clone-", ignore_cleanup_errors=True) as tmp:
        repo_dir = Path(tmp) / "repo"
        clone_repo(pr.clone_url, repo_dir, token=settings.github_token)
        # fork-safe: GitHub advertises PR refs even when head is elsewhere
        import subprocess

        subprocess.run(
            ["git", "fetch", "--quiet", "origin",
             f"refs/pull/{number}/head:refs/proof/head",
             f"refs/pull/{number}/base:refs/proof/base"],
            cwd=repo_dir, capture_output=True, check=False,
        )
        base_wt, head_wt = make_worktrees(
            repo_dir, pr.base_sha, pr.head_sha, Path(tmp) / "wt"
        )
        return review_worktrees(
            settings, repo_dir, pr.base_sha, pr.head_sha,
            base_wt, head_wt,
            pr_title=pr.title, pr_body=pr.body,
            run_dir=run_dir, log=log, post=post,
            owner=owner, repo=repo, number=number, neb=neb,
            base_label=f"{pr.base_ref}@{pr.base_sha[:7]}",
            head_label=f"{pr.head_ref}@{pr.head_sha[:7]}",
        )


def review_local(
    settings: Settings,
    repo_path: Path,
    base_ref: str,
    head_ref: str = "HEAD",
    runs_root: Path | None = None,
    log: Log = _default_log,
    neb: NebiusClient | None = None,
) -> RunOutcome:
    """Review two refs of a local working copy (any local checkout)."""
    repo_path = repo_path.resolve()
    run_id = make_run_id()
    # absolute: git worktree paths must not resolve relative to cwd
    run_dir = (runs_root or Path("runs")).resolve() / run_id

    _stage(log, 0, 5, f"reading local repo {repo_path} …")
    base_sha, head_sha = local_shas(repo_path, base_ref, head_ref)
    work_root = run_dir / "wt"
    work_root.mkdir(parents=True, exist_ok=True)
    local_clone = work_root / "repo"
    clone_repo(str(repo_path), local_clone, token=None)
    base_wt, head_wt = make_worktrees(local_clone, base_sha, head_sha, work_root)

    title = f"Local review: {base_ref} → {head_ref}"
    body = f"repo: {repo_path}"
    return review_worktrees(
        settings, local_clone, base_sha, head_sha,
        base_wt, head_wt,
        pr_title=title, pr_body=body,
        run_dir=run_dir, log=log, post=False, neb=neb,
        base_label=f"{base_ref}@{base_sha[:7]}",
        head_label=f"{head_ref}@{head_sha[:7]}",
    )
