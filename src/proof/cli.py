"""Proof command line.

    proof smoke                          # prove Nebius Token Factory works
    proof review-pr owner/repo --pr 123  # full pipeline on a GitHub PR
    proof review-local ./myrepo --base main
    proof serve                          # webhook server (needs .env + extra)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import Settings


def cmd_smoke(args: argparse.Namespace) -> int:
    """One tiny call to prove connectivity + list Nemotron models."""
    from .nebius import NebiusClient

    s = Settings.from_env()
    s.require_nebius()
    neb = NebiusClient(s.nebius_api_key, s.nebius_base_url, s.nebius_model)
    print(f"endpoint : {s.nebius_base_url}")
    print(f"model    : {s.nebius_model}")
    try:
        models = neb.list_models()
        nemotron = [m for m in models if "nemotron" in m.lower()]
        print(f"models   : {len(models)} available, {len(nemotron)} Nemotron")
        for m in nemotron[:8]:
            print(f"  · {m}")
    except Exception as e:  # noqa: BLE001
        print(f"models   : list failed ({e}) — will still try inference")
    reply = neb.complete("Reply with exactly: PROOF_OK", max_tokens=16)
    print(f"reply    : {reply.strip()!r}")
    print(f"usage    : {neb.usage.line()}")
    ok = "PROOF_OK" in reply
    print("SMOKE " + ("PASSED ✅" if ok else "INCONCLUSIVE ⚠️ (check model reply)"))
    return 0 if ok else 1


def cmd_review_pr(args: argparse.Namespace) -> int:
    from .orchestrator import review_pr

    s = Settings.from_env()
    owner, _, repo = args.repo.partition("/")
    if not owner or not repo:
        print("repo must look like: owner/name", file=sys.stderr)
        return 2
    outcome = review_pr(
        s, owner, repo, args.pr, post=not args.no_post
    )
    print("\n" + "=" * 60)
    print(outcome.markdown)
    print("=" * 60)
    print(f"artifacts: {outcome.run_dir}")
    if outcome.review_url:
        print(f"posted   : {outcome.review_url}")
    return 0


def cmd_review_local(args: argparse.Namespace) -> int:
    from .orchestrator import review_local

    s = Settings.from_env()
    outcome = review_local(
        s, Path(args.path), base_ref=args.base, head_ref=args.head
    )
    print("\n" + "=" * 60)
    print(outcome.markdown)
    print("=" * 60)
    print(f"artifacts: {outcome.run_dir}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn  # type: ignore
    except ImportError:
        print(
            "webhook server needs extras: pip install -e '.[server]'",
            file=sys.stderr,
        )
        return 2
    s = Settings.from_env()
    if not s.webhook_secret:
        print("WEBHOOK_SECRET is required for `proof serve`", file=sys.stderr)
        return 2
    uvicorn.run("proof.server:app", host="0.0.0.0", port=s.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="proof",
        description="Proof — the PR reviewer that runs your code and sees it.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("smoke", help="verify Nebius Token Factory connectivity")
    p.set_defaults(func=cmd_smoke)

    p = sub.add_parser("review-pr", help="review a GitHub pull request")
    p.add_argument("repo", help="owner/name")
    p.add_argument("--pr", type=int, required=True, help="PR number")
    p.add_argument(
        "--no-post",
        action="store_true",
        help="compute review but don't post it to GitHub",
    )
    p.set_defaults(func=cmd_review_pr)

    p = sub.add_parser("review-local", help="review two refs in a local repo")
    p.add_argument("path", help="path to git repository")
    p.add_argument("--base", required=True, help="base ref (e.g. main)")
    p.add_argument("--head", default="HEAD", help="head ref (default HEAD)")
    p.set_defaults(func=cmd_review_local)

    p = sub.add_parser("serve", help="run the GitHub webhook server")
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
