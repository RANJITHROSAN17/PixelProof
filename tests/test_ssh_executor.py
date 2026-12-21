"""Roadmap R2: Nebius AI Cloud SSH executor (PROOF_SSH_* → docker-on-VM).

All offline: subprocess is recorded, never executed. The contract mirrors
the docker executor — not configured → None → local behavior unchanged.
"""

import subprocess
from pathlib import Path

import proof.sandbox as sb
from proof.sandbox import DockerExecutor, SshTarget, make_executor


def test_from_env_unset_is_none():
    assert SshTarget.from_env({}) is None
    assert SshTarget.from_env({"PROOF_SSH_HOST": "  "}) is None


def test_from_env_full_and_defaults():
    t = SshTarget.from_env({
        "PROOF_SSH_HOST": "vm.nebius.example",
        "PROOF_SSH_USER": "ubuntu",
        "PROOF_SSH_KEY_PATH": "/keys/vm",
        "PROOF_SSH_PORT": "2222",
    })
    assert t is not None
    assert (t.host, t.user, t.key_path, t.port) == (
        "vm.nebius.example", "ubuntu", "/keys/vm", 2222)
    assert t.address == "ubuntu@vm.nebius.example"

    d = SshTarget.from_env({"PROOF_SSH_HOST": "vm"})
    assert d is not None and d.user == "ubuntu" and d.port == 22


def test_wrap_contains_key_user_and_login_shell():
    t = SshTarget(host="vm", user="u", key_path="/k/id", port=2200)
    argv = t.wrap("docker run -d")
    assert argv[:4] == ["ssh", "-p", "2200", "-o"]
    assert "/k/id" in argv
    assert "u@vm" in argv
    assert argv[-3:] == ["bash", "-lc", "docker run -d"]
    # BatchMode: no interactive password prompts on a preemptible VM
    assert "BatchMode=yes" in argv


class _Recorder:
    """Stands in for subprocess.run / Popen; records argv, returns canned."""

    def __init__(self, home_out="/home/ubuntu\n", fail_home=False):
        self.calls: list[list[str]] = []
        self.home_out = home_out
        self.fail_home = fail_home

    def run(self, argv, **kw):
        self.calls.append(list(argv))
        text = " ".join(argv)
        if "echo $HOME" in text:
            rc = 255 if self.fail_home else 0
            err = "" if not self.fail_home else "ssh: connect refused"
            return subprocess.CompletedProcess(
                argv, rc,
                "" if self.fail_home else self.home_out,
                err,
            )
        if argv and argv[0] == "rsync":
            return subprocess.CompletedProcess(argv, 0, "", "")
        return subprocess.CompletedProcess(argv, 0, "cid123\n", "")

    def __call__(self, argv, **kw):  # run_script uses run()
        return self.run(argv, **kw)


def _executor(tmp_path, rec, **kw) -> DockerExecutor:
    ex = DockerExecutor.__new__(DockerExecutor)  # skip docker binary check
    ex.image = "img"
    ex.workdir = tmp_path.resolve()
    ex.ssh = SshTarget(host="vm", user="u", key_path="/k")
    ex._containers = []
    ex._forwards = []
    ex._remote_dir = None
    return ex


def test_run_script_over_ssh_builds_remote_docker_command(tmp_path, monkeypatch):
    rec = _Recorder()
    monkeypatch.setattr(sb.subprocess, "run", rec.run)
    ex = _executor(tmp_path, rec)
    res = ex.run_script("npm test", timeout=60)
    assert res.ok and res.exit_code == 0
    joined = [" ".join(c) for c in rec.calls]
    # 1) home lookup  2) rsync worktree  3) remote docker run
    assert any("echo $HOME" in j for j in joined)
    assert any(j.startswith("rsync ") for j in joined)
    docker_call = [j for j in joined if "docker run --rm" in j]
    assert len(docker_call) == 1
    assert "bash -lc" in docker_call[0]
    assert "npm test" in docker_call[0]
    assert "/home/ubuntu/proof-worktrees" in docker_call[0]
    assert rec.calls[0][0] == "ssh" and "-i" in rec.calls[0]


def test_run_script_ssh_home_failure_is_honest(tmp_path, monkeypatch):
    rec = _Recorder(fail_home=True)
    monkeypatch.setattr(sb.subprocess, "run", rec.run)
    ex = _executor(tmp_path, rec)
    res = ex.run_script("npm test")
    assert not res.ok and res.exit_code == 1
    assert "home lookup" in res.log


def test_start_server_ssh_forwards_local_port(tmp_path, monkeypatch):
    rec = _Recorder()
    monkeypatch.setattr(sb.subprocess, "run", rec.run)

    class FakeFwd:
        def __init__(self, argv, **kw):
            self.argv = argv
            self.terminated = False

        def terminate(self):
            self.terminated = True

    monkeypatch.setattr(sb.subprocess, "Popen", FakeFwd)
    monkeypatch.setattr(sb, "_wait_ready", lambda cfg: None)

    ex = _executor(tmp_path, rec)
    cfg = sb.ProofConfig(
        dev="python3 -m http.server 5173", port=5173,
        ready_path="/", ready_timeout=1,
    )
    handle = ex.start_server(cfg)
    assert handle["kind"] == "ssh" and handle["cid"].startswith("proof-srv-")
    joined = [" ".join(c) for c in rec.calls]
    remote_start = [j for j in joined if "docker run -d" in j]
    assert len(remote_start) == 1 and "-p 127.0.0.1:5173:5173" in remote_start[0]
    # the port-forward argv: ssh … -N -L 127.0.0.1:5173:127.0.0.1:5173
    fwd_argv = " ".join(handle["forward"].argv)
    assert "-N" in handle["forward"].argv
    assert "-L" in handle["forward"].argv and "127.0.0.1:5173:127.0.0.1:5173" in fwd_argv

    ex.stop_server(handle)
    assert handle["forward"].terminated
    assert any("docker rm -f" in j for j in [" ".join(c) for c in rec.calls])


def test_make_executor_ssh_requires_host(tmp_path, monkeypatch):
    monkeypatch.setattr(sb, "SshTarget", SshTarget)
    monkeypatch.setenv("PROOF_EXECUTOR", "ssh")
    monkeypatch.delenv("PROOF_SSH_HOST", raising=False)

    class S:
        executor = "ssh"
        docker_image = "img"

    try:
        make_executor(S(), tmp_path)
        raise AssertionError("expected RuntimeError for ssh without host")
    except RuntimeError as e:
        assert "PROOF_SSH_HOST" in str(e)


def test_make_executor_auto_with_host_uses_ssh(tmp_path, monkeypatch):
    monkeypatch.setenv("PROOF_SSH_HOST", "vm.example")
    monkeypatch.setenv("PROOF_SSH_USER", "ubuntu")
    monkeypatch.delenv("PROOF_EXECUTOR", raising=False)

    class S:
        executor = "auto"
        docker_image = "img"

    ex = make_executor(S(), tmp_path)
    assert isinstance(ex, DockerExecutor)
    assert ex.ssh is not None and ex.ssh.host == "vm.example"


def test_make_executor_without_ssh_env_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.delenv("PROOF_SSH_HOST", raising=False)
    monkeypatch.delenv("PROOF_EXECUTOR", raising=False)
    monkeypatch.setattr(sb, "docker_available", lambda: False)

    class S:
        executor = "auto"
        docker_image = "img"

    ex = make_executor(S(), tmp_path)
    assert type(ex).__name__ == "LocalExecutor"
