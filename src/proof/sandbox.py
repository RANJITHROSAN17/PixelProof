"""Target-repo config + executors (local / docker / ssh-ready).

Executors run the *same* script contract in different places:
  * LocalExecutor  — trusted repos, zero-dependency quickstart (no Docker)
  * DockerExecutor — untrusted PRs (default when Docker is available)
  * DockerExecutor(ssh=…) — the same container API on a Nebius AI Cloud
    preemptible VM over SSH (PROOF_SSH_*; see docs/architecture.md)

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
import shlex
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


@dataclass(frozen=True)
class SshTarget:
    """Nebius AI Cloud VM reached over SSH (PROOF_SSH_* env, see .env.example).

    Not configured (no PROOF_SSH_HOST) → ``from_env`` returns None and every
    caller keeps its local behavior — the same honest-skip contract as the
    docker executor.
    """

    host: str
    user: str
    key_path: str = ""
    port: int = 22

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> SshTarget | None:
        src = os.environ if env is None else env
        host = (src.get("PROOF_SSH_HOST") or "").strip()
        if not host:
            return None
        user = (src.get("PROOF_SSH_USER") or "").strip() or "ubuntu"
        key = (src.get("PROOF_SSH_KEY_PATH") or "").strip()
        try:
            port = int((src.get("PROOF_SSH_PORT") or "22").strip())
        except ValueError:
            port = 22
        return cls(host=host, user=user, key_path=key, port=port)

    @property
    def address(self) -> str:
        return f"{self.user}@{self.host}"

    def base(self) -> list[str]:
        """ssh argv up to (not including) the remote command."""
        args = [
            "ssh",
            "-p", str(self.port),
            "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=accept-new",
            "-o", "ConnectTimeout=10",
        ]
        if self.key_path:
            args += ["-i", self.key_path]
        args.append(self.address)
        return args

    def wrap(self, command: str) -> list[str]:
        """Full argv: run `command` through a login shell on the VM."""
        return self.base() + ["bash", "-lc", command]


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
    """Throwaway containers — the safe path for untrusted PR code.

    With ``ssh`` set (PROOF_SSH_HOST configured), the *same* docker
    commands run on a Nebius AI Cloud preemptible VM: the worktree is
    rsynced once, containers start there, and a local port-forward lets
    capture/`_wait_ready` reach the VM's mapped port at 127.0.0.1.
    """

    def __init__(self, image: str, workdir: Path,
                 ssh: SshTarget | None = None) -> None:
        if ssh is None and shutil.which("docker") is None:
            raise RuntimeError(
                "docker not found — use PROOF_EXECUTOR=local for trusted "
                "repos, or install Docker: https://docs.docker.com/get-docker/"
            )
        self.image = image
        self.workdir = workdir.resolve()
        self.ssh = ssh
        self._containers: list[str] = []
        self._forwards: list[subprocess.Popen] = []
        self._remote_dir: str | None = None

    def _docker(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["docker", *args], capture_output=True, text=True, check=check
        )

    def sync(self) -> str:
        """rsync the worktree to the VM once; returns the remote path."""
        if self._remote_dir is not None:
            return self._remote_dir
        if self.ssh is None:
            raise RuntimeError("sync() only applies to the ssh executor")
        home_proc = subprocess.run(
            self.ssh.wrap("echo $HOME"),
            capture_output=True, text=True, check=False,
        )
        lines = (home_proc.stdout or "").strip().splitlines()
        home = lines[-1].strip() if lines else ""
        if home_proc.returncode != 0 or not home:
            raise RuntimeError(
                "ssh home lookup failed: "
                + ((home_proc.stderr or "").strip() or f"exit {home_proc.returncode}")
            )
        remote = f"{home}/proof-worktrees/{self.workdir.name}"
        rsync_e = " ".join(
            shlex.quote(a) for a in (
                ["ssh", "-p", str(self.ssh.port)]
                + (["-i", self.ssh.key_path] if self.ssh.key_path else [])
            )
        )
        proc = subprocess.run(
            ["rsync", "-az", "--delete", "-e", rsync_e,
             f"{self.workdir}/", f"{self.ssh.address}:{remote}/"],
            capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                "rsync to VM failed: " + ((proc.stderr or "").strip() or f"exit {proc.returncode}")
            )
        self._remote_dir = remote
        return remote

    def run_script(self, script: str, timeout: int = 900) -> ExecResult:
        started = time.perf_counter()
        if self.ssh is not None:
            try:
                remote = self.sync()
                name = f"proof-run-{uuid.uuid4().hex[:8]}"
                cmd = (
                    f"docker run --rm --name {name} "
                    f"-v {shlex.quote(remote)}:/work -w /work "
                    f"{shlex.quote(self.image)} bash -lc {shlex.quote(script)}"
                )
                proc = subprocess.run(
                    self.ssh.wrap(cmd),
                    capture_output=True, text=True,
                    timeout=timeout, check=False,
                )
                return ExecResult(
                    ok=proc.returncode == 0,
                    exit_code=proc.returncode,
                    log=(proc.stdout or "") + (proc.stderr or ""),
                    duration_s=time.perf_counter() - started,
                )
            except subprocess.TimeoutExpired:
                return ExecResult(
                    ok=False, exit_code=124,
                    log=f"remote script timed out after {timeout}s",
                    duration_s=time.perf_counter() - started,
                )
            except RuntimeError as e:
                return ExecResult(
                    ok=False, exit_code=1, log=str(e),
                    duration_s=time.perf_counter() - started,
                )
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
        if self.ssh is not None:
            remote = self.sync()
            cmd = (
                f"docker run -d --name {name} "
                f"-p 127.0.0.1:{cfg.port}:{cfg.port} "
                f"-v {shlex.quote(remote)}:/work -w /work "
                f"{shlex.quote(self.image)} bash -lc {shlex.quote(cfg.dev)}"
            )
            proc = subprocess.run(
                self.ssh.wrap(cmd),
                capture_output=True, text=True, check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    "failed to start remote server: "
                    + ((proc.stderr or proc.stdout or "").strip()
                       or f"exit {proc.returncode}")
                )
            self._containers.append(name)
            # local forward: capture + _wait_ready keep hitting 127.0.0.1
            fwd = subprocess.Popen(
                self.ssh.base() + [
                    "-N", "-L",
                    f"127.0.0.1:{cfg.port}:127.0.0.1:{cfg.port}",
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            self._forwards.append(fwd)
            try:
                _wait_ready(cfg)
            except Exception:
                self.stop_server({"kind": "ssh", "cid": name, "forward": fwd})
                raise
            return {"kind": "ssh", "cid": name, "forward": fwd}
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
        if isinstance(handle, dict) and handle.get("kind") == "ssh":
            cid = str(handle.get("cid", ""))
            fwd = handle.get("forward")
            if isinstance(fwd, subprocess.Popen):
                fwd.terminate()
                if fwd in self._forwards:
                    self._forwards.remove(fwd)
            if cid and self.ssh is not None:
                subprocess.run(
                    self.ssh.wrap(f"docker rm -f {shlex.quote(cid)}"),
                    capture_output=True, text=True, check=False,
                )
            if cid in self._containers:
                self._containers.remove(cid)
            return
        cid = str(handle)
        self._docker("rm", "-f", cid, check=False)
        if cid in self._containers:
            self._containers.remove(cid)

    def cleanup(self) -> None:
        for cid in list(self._containers):
            self.stop_server(
                {"kind": "ssh", "cid": cid, "forward": None}
                if self.ssh is not None else cid
            )
        for fwd in list(self._forwards):
            fwd.terminate()
        self._forwards.clear()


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
    """PROOF_EXECUTOR = auto | local | docker | ssh (default auto).

    PROOF_SSH_HOST configured → docker-on-VM (ssh) for auto/docker/ssh;
    PROOF_EXECUTOR=ssh without PROOF_SSH_HOST fails loudly (misconfig must
    not silently fall back to local).
    """
    choice = (getattr(settings, "executor", "") or "auto").lower()
    target = SshTarget.from_env()
    if choice == "local":
        return LocalExecutor(worktree)
    if choice == "ssh":
        if target is None:
            raise RuntimeError(
                "PROOF_EXECUTOR=ssh but PROOF_SSH_HOST is not set — "
                "configure the VM (see .env.example) or use auto/local"
            )
        return DockerExecutor(settings.docker_image, worktree, ssh=target)
    if target is not None:
        return DockerExecutor(settings.docker_image, worktree, ssh=target)
    if choice == "docker":
        return DockerExecutor(settings.docker_image, worktree)
    # auto
    if docker_available():
        return DockerExecutor(settings.docker_image, worktree)
    return LocalExecutor(worktree)
