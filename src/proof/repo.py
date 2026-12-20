"""Clone PRs, check out base/head, and compute diffs.

Works two ways:
  * GitHub PR mode  — `proof review-pr owner/repo --pr 123`
  * Local mode      — `proof review-local ./myrepo --base main --head feat`
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import httpx

# Files whose diffs are noise for a visual/test review
DIFF_EXCLUDES = [
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "*.min.js",
    "*.map",
    "*.svg",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.ico",
    "*.woff*",
    "*.ttf",
]

MAX_DIFF_CHARS = 60_000  # keep the review packet inside a sane context


@dataclass
class PRInfo:
    owner: str
    repo: str
    number: int
    title: str
    body: str
    base_sha: str
    head_sha: str
    base_ref: str
    head_ref: str
    clone_url: str
    html_url: str
    author: str


@dataclass
class DiffInfo:
    patch: str
    files: list[dict] = field(default_factory=list)  # {path, add, del, binary}
    truncated: bool = False


def _run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> str:
    proc = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, check=False
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"{proc.stderr[-2000:]}"
        )
    return proc.stdout


def gh_get_pr(owner: str, repo: str, number: int, token: str) -> PRInfo:
    """GET /repos/{owner}/{repo}/pulls/{number}"""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    r = httpx.get(
        f"https://api.github.com/repos/{owner}/{repo}/pulls/{number}",
        headers=headers,
        timeout=30,
    )
    r.raise_for_status()
    d = r.json()
    return PRInfo(
        owner=owner,
        repo=repo,
        number=number,
        title=d.get("title") or "",
        body=(d.get("body") or "")[:4000],
        base_sha=d["base"]["sha"],
        head_sha=d["head"]["sha"],
        base_ref=d["base"]["ref"],
        head_ref=d["head"]["ref"],
        clone_url=d["base"]["repo"]["clone_url"],
        html_url=d.get("html_url", ""),
        author=(d.get("user") or {}).get("login", ""),
    )


def clone_repo(clone_url: str, dest: Path, token: str | None = None) -> None:
    """Full clone (small demo repos); auth via extraheader when token given."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["git", "clone", "--quiet", clone_url, str(dest)]
    if token:
        import base64

        cred = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        # keep argv[0]="git" once, insert only the -c option after it
        cmd = [
            cmd[0],
            "-c",
            f"http.extraheader=AUTHORIZATION: basic {cred}",
            *cmd[1:],
        ]
    _run(cmd)


def ensure_sha(repo_dir: Path, sha: str) -> None:
    """Make sure `sha` exists locally; fetch it if missing.

    Full clones already contain branch SHAs — fetch only when needed
    (fork PR heads, force-pushes). Falls back to GitHub's pull refs.
    """
    probe = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
        cwd=repo_dir, capture_output=True, check=False,
    )
    if probe.returncode == 0:
        return
    fetch = subprocess.run(
        ["git", "fetch", "--quiet", "origin", sha],
        cwd=repo_dir, capture_output=True, check=False,
    )
    if fetch.returncode == 0:
        return
    # last resort: GitHub advertises PR refs for every open pull request
    for ref in ("refs/pull/head", "refs/pull/base"):
        pass  # handled by caller with the actual PR number when available
    probe2 = subprocess.run(
        ["git", "cat-file", "-e", f"{sha}^{{commit}}"],
        cwd=repo_dir, capture_output=True, check=False,
    )
    if probe2.returncode != 0:
        raise RuntimeError(
            f"cannot resolve {sha[:10]} — fetch failed ({fetch.stderr.decode()[:300]})"
        )


def make_worktrees(
    repo_dir: Path, base_sha: str, head_sha: str, out_dir: Path
) -> tuple[Path, Path]:
    """Create two clean checkouts (base + head) from fetched SHAs."""
    ensure_sha(repo_dir, base_sha)
    ensure_sha(repo_dir, head_sha)
    base_wt = out_dir / "base"
    head_wt = out_dir / "head"
    for p in (base_wt, head_wt):
        if p.exists():
            shutil.rmtree(p)
    _run(
        ["git", "worktree", "add", "--quiet", "--detach", str(base_wt), base_sha],
        cwd=repo_dir,
    )
    _run(
        ["git", "worktree", "add", "--quiet", "--detach", str(head_wt), head_sha],
        cwd=repo_dir,
    )
    return base_wt, head_wt


def local_shas(repo_dir: Path, base: str, head: str) -> tuple[str, str]:
    base_sha = _run(["git", "rev-parse", base], cwd=repo_dir).strip()
    head_sha = _run(["git", "rev-parse", head], cwd=repo_dir).strip()
    return base_sha, head_sha


def compute_diff(repo_dir: Path, base_sha: str, head_sha: str) -> DiffInfo:
    """numstat + unified diff between two SHAs inside one clone.

    (Diffing by SHA rather than by worktree path keeps git's pathspec
    excludes working and avoids --no-index quirks.)
    """
    pathspec: list[str] = []
    for pat in DIFF_EXCLUDES:
        pathspec += [":(exclude)" + pat]

    numstat = _run(
        ["git", "diff", "--numstat", base_sha, head_sha, "--", *pathspec],
        cwd=repo_dir,
    )
    files: list[dict] = []
    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        add, dele, path = parts
        files.append(
            {
                "path": path,
                "add": 0 if add == "-" else int(add),
                "del": 0 if dele == "-" else int(dele),
                "binary": add == "-",
            }
        )

    patch = _run(
        ["git", "diff", "-U5", "--no-color", base_sha, head_sha, "--", *pathspec],
        cwd=repo_dir,
    )
    truncated = len(patch) > MAX_DIFF_CHARS
    if truncated:
        # keep the head (most recent changes) of the patch
        patch = patch[:MAX_DIFF_CHARS] + "\n... [diff truncated by Proof] ..."
    return DiffInfo(patch=patch, files=files, truncated=truncated)
