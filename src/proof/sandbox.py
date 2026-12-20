"""Target-repo config + executors (local / docker / ssh-ready).

Executors run the *same* script contract in different places:
  * LocalExecutor  — trusted repos, zero-dependency quickstart (no Docker)
  * DockerExecutor — untrusted PRs (default when Docker is available)
  * (phase 2) SSHExecutor — a Nebius AI Cloud VM over SSH

Target repos describe themselves with an optional `proof.toml`:

    [proof]
    install = "npm ci"
    test    = "npm test -- --runInBand"
    dev     = "npm run dev"
    port    = 3000
    ready_path = "/"
    routes = ["/", "/pricing"]
    mask_selectors = [".timestamp", "[data-dynamic]"]
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import time
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

try:
    import tomllib  # python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]


@dataclass
class ProofConfig:
    """How to build/test/run the target repository."""

    install: str = ""
    test: str = ""
    dev: str = ""
    port: int = 3000
    ready_path: str = "/"
    ready_timeout: int = 60
    routes: list[str] = field(default_factory=lambda: ["/"])
    mask_selectors: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, worktree: Path) -> "ProofConfig":
        cfg = cls()
        toml_path = worktree / "proof.toml"
        if not toml_path.exists():
            # common defaults per ecosystem
            if (worktree / "package.json").exists():
                cfg.install = "npm ci || npm install"
                cfg.test = "npm test -- --runInBand || npm test"
                cfg.dev = "npm run dev"
                cfg.port = 5173
                cfg.ready_path = "/"
            elif (worktree / "pyproject.toml").exists() or (
                worktree / "requirements.txt"
            ).exists():
                cfg.install = "pip install -e '.[dev]' || pip install -r requirements.txt"
                cfg.test = "pytest -q || true"
            return cfg
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        section = data.get("proof", {})
        for key in (
            "install",
            "test",
            "dev",
            "port",
            "ready_path",
            "ready_timeout",
            "routes",
            "mask_selectors",
        ):
            if key in section:
                setattr(cfg, key, section[key])
        return cfg


@dataclass
class ExecResult:
    ok: bool
    exit_code: int
    log: str
    duration_s: float


class Executor(Protocol):
    """Runs scripts and long-lived dev servers for one worktree."""

    def run_script(self, script: str, timeout: int = 900) -> ExecResult: ...

    def start_server(self, cfg: ProofConfig) -> Any: ...

    def stop_server(self, handle: Any) -> None: ...

    def cleanup(self) -> None: ...


# ---------------------------------------------------------------------- #
class LocalExecutor:
    """Runs everything directly on the host. Trusted code only —
    this is the zero-dependency path (`proof review-local .` just works)."""

    def __init__(self, workdir: Path) -> None:
        self.workdir = workdir.resolve()
        self._procs: list[subprocess.Popen] = []

    def run_script(self, script: str, timeout: int = 900) -> ExecResult:
        started = time.perf_counter()
        try:
            proc = subprocess.run(
                ["bash", "-lc", script],
                cwd=self.workdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            log = (proc.stdout or "") + (proc.stderr or "")
            return ExecResult(
                ok=proc.returncode == 0,
                exit_code=proc.returncode,
                log=log,
                duration_s=time.perf_counter() - started,
            )
        except subprocess.TimeoutExpired as e:
            return ExecResult(
                ok=False,
                exit_code=124,
                log=f"timeout after {timeout}s\n{e.stdout or ''}",
                duration_s=time.perf_counter() - started,
            )

    def start_server(self, cfg: ProofConfig) -> Any:
        if not cfg.dev:
            raise RuntimeError("no dev command configured — nothing to run")
        proc = subprocess.Popen(
            ["bash", "-lc", cfg.dev],
            cwd=self.workdir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        self._procs.append(proc)
        _wait_ready(cfg)
        return proc

    def stop_server(self, handle: Any) -> None:
        proc: subprocess.Popen = handle
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:  # noqa: BLE001
                pass
        if proc in self._procs:
            self._procs.remove(proc)

    def cleanup(self) -> None:
        for proc in list(self._procs):
            self.stop_server(proc)


# ---------------------------------------------------------------------- #
class DockerExecutor:
    """Throwaway containers — the safe path for untrusted PR code."""

    def __init__(self, image: str, workdir: Path) -> None:
        if shutil.which("docker") is None:
            raise RuntimeError(
                "docker not found — use PROOF_EXECUTOR=local for trusted "
                "repos, or install Docker: https://docs.docker.com/get-docker/"
            )
        self.image = image
        self.workdir = workdir.resolve()
        self._containers: list[str] = []

    def _docker(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["docker", *args], capture_output=True, text=True, check=check
        )

    def run_script(self, script: str, timeout: int = 900) -> ExecResult:
        started = time.perf_counter()
        proc = self._docker(
            "run",
            "--rm",
            "--name",
            f"proof-run-{uuid.uuid4().hex[:8]}",
            "-v",
            f"{self.workdir}:/work",
            "-w",
            "/work",
            self.image,
            "bash",
            "-lc",
            script,
            check=False,
        )
        return ExecResult(
            ok=proc.returncode == 0,
            exit_code=proc.returncode,
            log=(proc.stdout or "") + (proc.stderr or ""),
            duration_s=time.perf_counter() - started,
        )

    def start_server(self, cfg: ProofConfig) -> Any:
        if not cfg.dev:
            raise RuntimeError("no dev command configured — nothing to run")
        name = f"proof-srv-{uuid.uuid4().hex[:8]}"
        proc = self._docker(
            "run",
            "-d",
            "--name",
            name,
            "-p",
            f"127.0.0.1:{cfg.port}:{cfg.port}",
            "-v",
            f"{self.workdir}:/work",
            "-w",
            "/work",
            self.image,
            "bash",
            "-lc",
            cfg.dev,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"failed to start server: {proc.stderr}")
        cid = proc.stdout.strip()
        self._containers.append(cid)
        _wait_ready(cfg)
        return cid

    def stop_server(self, handle: Any) -> None:
        cid = str(handle)
        self._docker("rm", "-f", cid, check=False)
        if cid in self._containers:
            self._containers.remove(cid)

    def cleanup(self) -> None:
        for cid in list(self._containers):
            self.stop_server(cid)


# ---------------------------------------------------------------------- #
def _wait_ready(cfg: ProofConfig) -> None:
    url = f"http://127.0.0.1:{cfg.port}{cfg.ready_path}"
    deadline = time.time() + cfg.ready_timeout
    last_err = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status < 500:
                    return
        except Exception as e:  # noqa: BLE001 — retry any connection error
            last_err = str(e)
        time.sleep(1.0)
    raise RuntimeError(f"server never became ready at {url}: {last_err}")


def docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        proc = subprocess.run(
            ["docker", "info"], capture_output=True, timeout=5, check=False
        )
        return proc.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def make_executor(settings: Any, worktree: Path) -> Executor:
    """PROOF_EXECUTOR = auto | local | docker (default auto)."""
    choice = (getattr(settings, "executor", "") or "auto").lower()
    if choice == "local":
        return LocalExecutor(worktree)
    if choice == "docker":
        return DockerExecutor(settings.docker_image, worktree)
    # auto
    if docker_available():
        return DockerExecutor(settings.docker_image, worktree)
    return LocalExecutor(worktree)
