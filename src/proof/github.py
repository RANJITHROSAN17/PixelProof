"""GitHub side: read PRs, publish screenshots to an artifacts branch,
and post the Proof review.

Two posting paths:
  * native REST (default, zero extra accounts)
  * Composio GitHub toolkit (optional phase-2 — unlocks the Best Use of
    Composio track; same markdown, different transport)
"""

from __future__ import annotations

import base64
import subprocess
import uuid
from pathlib import Path

import httpx

from .config import Settings

API = "https://api.github.com"


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


# ---------------------------------------------------------------------- #
def push_artifacts(
    settings: Settings,
    owner: str,
    repo: str,
    files: list[Path],
    run_id: str,
) -> dict[Path, str]:
    """Publish screenshot files to the `proof-artifacts` branch and return
    {local_path: raw_url} for embedding in the review comment.

    GitHub comments cannot host uploads, so we keep evidence in-repo.
    """
    if not files:
        return {}
    import tempfile

    token = settings.github_token
    auth = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    gh = f"-c http.extraheader=AUTHORIZATION: basic {auth}"
    branch = settings.artifacts_branch

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        wt = Path(tmp) / "artifacts"
        wt.mkdir()
        _git(gh, wt, "init", "--quiet")
        _git(gh, wt, "remote", "add", "origin",
             f"https://github.com/{owner}/{repo}.git")
        # reuse existing artifacts branch if present, else orphan-create
        fetched = _git(
            gh, wt, "fetch", "--quiet", "--depth", "1", "origin", branch,
            check=False,
        )
        if fetched.returncode == 0:
            _git(gh, wt, "checkout", "--quiet", "-B", branch, "FETCH_HEAD")
        else:
            _git(gh, wt, "checkout", "--quiet", "--orphan", branch)
            _git(gh, wt, "rm", "-rf", "--quiet", ".", check=False)

        dest_root = wt / run_id
        urls: dict[Path, str] = {}
        # base/head shots share filenames (shots/base/x.png vs shots/head/x.png)
        # — publish under the parent dir name so they never overwrite.
        used: set[str] = set()
        for f in files:
            rel = f"{f.parent.name}/{f.name}"
            if rel in used:
                rel = f"{f.parent.name}/{len(used)}_{f.name}"
            used.add(rel)
            dest = dest_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(f.read_bytes())
            urls[f] = (
                f"https://raw.githubusercontent.com/{owner}/{repo}/"
                f"{branch}/{run_id}/{rel}"
            )

        _git(gh, wt, "add", "-A")
        _git(
            gh, wt, "-c", "user.name=Proof Bot", "-c",
            "user.email=proof@localhost", "commit", "--quiet",
            "-m", f"proof: review artifacts {run_id}",
        )
        _git(gh, wt, "push", "--quiet", "origin", branch)
        return urls


def _git(
    auth_header: str, cwd: Path, *args: str, check: bool = True
) -> subprocess.CompletedProcess:
    """git with an auth `-c http.extraheader=...` when auth_header is set.

    auth_header must be exactly: `-c http.extraheader=AUTHORIZATION: basic <b64>`
    """
    cmd: list[str] = ["git"]
    if auth_header:
        flag, _, value = auth_header.partition(" ")
        cmd += [flag, value]  # ['-c', 'http.extraheader=AUTHORIZATION: ...']
    cmd += list(args)
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"git failed: {' '.join(args)}\n{proc.stderr[-1500:]}"
        )
    return proc


# ---------------------------------------------------------------------- #
def post_review(
    settings: Settings,
    owner: str,
    repo: str,
    number: int,
    markdown: str,
    verdict: str,
) -> str:
    """POST /repos/{o}/{r}/pulls/{n}/reviews — returns the review URL."""
    event = {
        "approve": "APPROVE",
        "request_changes": "REQUEST_CHANGES",
    }.get(verdict, "COMMENT")
    r = httpx.post(
        f"{API}/repos/{owner}/{repo}/pulls/{number}/reviews",
        headers=_headers(settings.github_token),
        json={"body": markdown, "event": event},
        timeout=30,
    )
    # Never fail the run because GitHub said "cannot approve own PR" etc. —
    # fall back to a plain issue comment so evidence still lands.
    if r.status_code >= 300:
        r2 = httpx.post(
            f"{API}/repos/{owner}/{repo}/issues/{number}/comments",
            headers=_headers(settings.github_token),
            json={"body": markdown},
            timeout=30,
        )
        r2.raise_for_status()
        return r2.json().get("html_url", "")
    r.raise_for_status()
    return r.json().get("html_url", "")


# Merge-gating commit status: turns the review from an advisory comment
# into an ENFORCEABLE check — maintainers add `proof/visual-review` to
# required status checks and CHANGES_REQUESTED blocks the merge.
STATUS_CONTEXT = "proof/visual-review"


def status_state(verdict: str) -> tuple[str, str]:
    """Pure verdict -> (GitHub state, verb) mapping — unit-tested."""
    v = (verdict or "").lower()
    if v in ("request_changes", "changes_requested"):
        return "failure", "changes requested"
    if v == "approve":
        return "success", "approve"
    return "success", "comment"


def post_commit_status(
    settings: Settings,
    owner: str,
    repo: str,
    sha: str,
    verdict: str,
    *,
    issues: int = 0,
    visual: int = 0,
    cost_usd: float | None = None,
    target_url: str = "",
) -> str:
    """POST /repos/{o}/{r}/commits/{sha}/status — returns the posted
    description, or "" on any failure. Never raises: the review comment is
    the primary artifact; the status is best-effort by contract."""
    state, verb = status_state(verdict)
    desc = f"Proof {verb}"
    if issues:
        desc += f" \u00b7 {issues} issue{'s' if issues != 1 else ''}"
    if visual:
        desc += f" ({visual} visual)"
    if cost_usd is not None:
        desc += f" \u00b7 ~${cost_usd:.4f}"
    desc = desc[:140]
    payload = {"state": state, "description": desc, "context": STATUS_CONTEXT}
    if target_url:
        payload["target_url"] = target_url
    try:
        r = httpx.post(
            f"{API}/repos/{owner}/{repo}/commits/{sha}/status",
            headers=_headers(settings.github_token),
            json=payload,
            timeout=30,
        )
        r.raise_for_status()
        return desc
    except Exception:  # noqa: BLE001 — best-effort by contract
        return ""


def make_run_id() -> str:
    import time

    return time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
