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


def make_run_id() -> str:
    import time

    return time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
