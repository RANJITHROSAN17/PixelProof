"""Environment doctor — one command to know if Proof can run, and what
to fix. Used by `proof doctor`."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Check:
    name: str
    ok: bool
    fix: str = ""
    required: bool = True  # required=False → advisory only
    detail: str = ""


def _has_chromium() -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    base = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH",
                               Path.home() / ".cache" / "ms-playwright"))
    if not base.exists():
        return False
    return any(base.glob("chromium*"))


def run_checks(settings=None) -> list[Check]:
    from .config import Settings

    settings = settings or Settings.from_env()
    checks: list[Check] = []

    # --- core (required) ---
    checks.append(Check(
        "python >= 3.11",
        sys.version_info >= (3, 11),
        "install python3.11+ (e.g. pyenv install 3.12)",
    ))
    try:
        importlib.import_module("proof")
        checks.append(Check("proof package importable", True))
    except Exception as e:  # noqa: BLE001
        checks.append(Check("proof package importable", False,
                            f"pip install -e . ({e})"))
    try:
        importlib.import_module("PIL")
        checks.append(Check("Pillow (pixel measurement)", True))
    except ImportError:
        checks.append(Check("Pillow (pixel measurement)", False,
                            "pip install -e ."))
    checks.append(Check(
        "playwright + chromium (screenshots)",
        _has_chromium(),
        "pip install playwright && python -m playwright install chromium",
    ))

    # --- live model (advisory) ---
    checks.append(Check(
        "NEBIUS_API_KEY (live model calls)",
        bool(settings.nebius_api_key),
        "tokenfactory.nebius.com → Profile → API Keys → .env",
        required=False,
        detail="offline runs and tests work without it",
    ))
    checks.append(Check(
        "GITHUB_TOKEN (posting reviews)",
        bool(settings.github_token),
        "GitHub → Settings → Developer settings → PAT (repo scope) → .env",
        required=False,
    ))
    checks.append(Check(
        "TAVILY_API_KEY (dependency advisories)",
        bool(settings.tavily_api_key),
        "app.tavily.com → API Keys → .env (enables the Tavily track)",
        required=False,
        detail="optional — advisory step skips without it",
    ))
    checks.append(Check(
        "docker daemon (untrusted-PR sandbox)",
        _docker_ok(),
        "install Docker, or set PROOF_EXECUTOR=local for trusted repos",
        required=False,
        detail="local executor used when absent",
    ))

    return checks


def _docker_ok() -> bool:
    if shutil.which("docker") is None:
        return False
    import subprocess

    try:
        return subprocess.run(
            ["docker", "info"], capture_output=True, timeout=5
        ).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def print_report(checks: list[Check]) -> int:
    """Pretty checklist; returns process exit code (0 = all required ok)."""
    all_required_ok = True
    print("\nProof doctor")
    print("=" * 62)
    for c in checks:
        if c.ok:
            mark = "✅"
        elif c.required:
            mark = "❌"
            all_required_ok = False
        else:
            mark = "⚠️ "
        line = f"{mark} {c.name}"
        if c.detail and not c.ok:
            line += f"  [{c.detail}]"
        print(line)
        if not c.ok and c.fix:
            print(f"     fix: {c.fix}")

    live = any(c.name.startswith("NEBIUS") and c.ok for c in checks)
    gh = any(c.name.startswith("GITHUB") and c.ok for c in checks)
    shots = any(c.name.startswith("playwright") and c.ok for c in checks)

    print("-" * 62)
    states = [
        ("offline capture", shots or True),  # core always checkable
        ("live model", live and shots),
        ("GitHub posting", live and gh),
    ]
    for label, ok in states:
        print(f"{'✅' if ok else '❌'} ready: {label}")
    print("=" * 62)
    return 0 if all_required_ok else 1
