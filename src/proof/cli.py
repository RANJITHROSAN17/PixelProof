"""Proof command line.

    proof doctor                        # check everything, get fix hints
    proof view [run_dir]                # open the review dashboard
    proof smoke                         # prove Nebius Token Factory works
    proof review-pr owner/repo --pr 123 # full pipeline on a GitHub PR
    proof review-local ./repo --base main
    proof serve                         # webhook server
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


# ---------------------------------------------------------------- doctor
def cmd_doctor(args: argparse.Namespace) -> int:
    from .config import Settings
    from .doctor import print_report, run_checks

    checks = run_checks(Settings.from_env())
    return print_report(checks)


# ------------------------------------------------------------------ view
def cmd_view(args: argparse.Namespace) -> int:
    from .viewer import latest_run, serve, write_run_page

    if args.run_dir:
        run_dir = Path(args.run_dir)
        if not run_dir.exists():
            print(f"no such run: {run_dir}", file=sys.stderr)
            return 2
    else:
        run_dir = latest_run()
        if run_dir is None:
            print(
                "no runs found — run `proof review-pr` or `proof review-local` first",
                file=sys.stderr,
            )
            return 2
    write_run_page(run_dir)
    print(f"[proof] serving {run_dir}")
    serve(run_dir, port=args.port, open_browser=not args.no_browser)
    return 0


# ---------------------------------------------------------------- smoke
def cmd_smoke(args: argparse.Namespace) -> int:
    """One tiny call to prove connectivity + list Nemotron models."""
    from .config import Settings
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


# ------------------------------------------------------------ review-pr
def cmd_review_pr(args: argparse.Namespace) -> int:
    from .config import Settings
    from .orchestrator import review_pr

    s = Settings.from_env()
    owner, _, repo = args.repo.partition("/")
    if not owner or not repo:
        print("repo must look like: owner/name", file=sys.stderr)
        return 2
    outcome = review_pr(s, owner, repo, args.pr, post=not args.no_post)
    print("\n" + "=" * 60)
    print(outcome.markdown)
    print("=" * 60)
    print(f"artifacts: {outcome.run_dir}")
    if outcome.page:
        print(f"dashboard: {outcome.page}  (proof view)")
    if outcome.review_url:
        print(f"posted   : {outcome.review_url}")
    return 0


# -------------------------------------------------------- review-local
def resolve_local_neb(settings, mock: bool = False):
    """Live client, or a clearly-labeled offline mock.

    Zero-key runs must still work (demo-first rule: the pipeline is always
    demonstrable) — but the mock is loudly labeled, never passed off as live.
    Returns (neb_or_None, mode) where None means "build the live client".
    """
    from .mock import MockNebius
    if mock:
        return MockNebius(), "mock (--mock)"
    if not settings.nebius_api_key:
        return MockNebius(), "mock (NEBIUS_API_KEY not set — offline fallback)"
    return None, "live"


def cmd_review_local(args: argparse.Namespace) -> int:
    from .config import Settings
    from .orchestrator import review_local

    s = Settings.from_env()
    neb, mode = resolve_local_neb(s, mock=args.mock)
    if mode != "live":
        print(
            f"\n⚠ offline mode: {mode}\n"
            "  Running the full pipeline with a LABELED mock model — the review\n"
            "  below says MOCK in its footer. Set NEBIUS_API_KEY for real reviews.\n",
            file=sys.stderr,
        )
    outcome = review_local(
        s, Path(args.path), base_ref=args.base, head_ref=args.head, neb=neb
    )
    print("\n" + "=" * 60)
    print(outcome.markdown)
    print("=" * 60)
    print(f"artifacts: {outcome.run_dir}")
    if outcome.page:
        print(f"dashboard: {outcome.page}  (proof view)")
    return 0


# ---------------------------------------------------------------- serve
def cmd_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn  # type: ignore
    except ImportError:
        print(
            "webhook server needs extras: pip install -e '.[server]'",
            file=sys.stderr,
        )
        return 2
    from .config import Settings

    s = Settings.from_env()
    if not s.webhook_secret:
        print("WEBHOOK_SECRET is required for `proof serve`", file=sys.stderr)
        return 2
    uvicorn.run("proof.server:app", host="0.0.0.0", port=s.port)
    return 0


# ---------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="proof",
        description="Proof — the PR reviewer that runs your code and sees it.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("doctor", help="check environment + fix hints")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("view", help="serve the latest run's dashboard")
    p.add_argument("run_dir", nargs="?", help="specific runs/<id> (default: latest)")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--no-browser", action="store_true")
    p.set_defaults(func=cmd_view)

    p = sub.add_parser("smoke", help="verify Nebius Token Factory connectivity")
    p.set_defaults(func=cmd_smoke)

    p = sub.add_parser("review-pr", help="review a GitHub pull request")
    p.add_argument("repo", help="owner/name")
    p.add_argument("--pr", type=int, required=True, help="PR number")
    p.add_argument("--no-post", action="store_true",
                   help="compute review but don't post it to GitHub")
    p.set_defaults(func=cmd_review_pr)

    p = sub.add_parser("review-local", help="review two refs in a local repo")
    p.add_argument("path", help="path to git repository")
    p.add_argument("--base", required=True, help="base ref (e.g. main)")
    p.add_argument("--head", default="HEAD", help="head ref (default HEAD)")
    p.add_argument("--mock", action="store_true",
                   help="offline labeled mock model (auto when no API key)")
    p.set_defaults(func=cmd_review_local)

    p = sub.add_parser("serve", help="run the GitHub webhook server")
    p.set_defaults(func=cmd_serve)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
