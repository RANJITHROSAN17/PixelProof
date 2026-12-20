"""LocalExecutor tests — real subprocesses, no docker required."""

import time
from pathlib import Path

import pytest

from proof.sandbox import LocalExecutor, ProofConfig, make_executor


def test_run_script_success(tmp_path):
    ex = LocalExecutor(tmp_path)
    r = ex.run_script("echo hello && echo world")
    assert r.ok
    assert "hello" in r.log and "world" in r.log
    assert r.exit_code == 0


def test_run_script_failure_is_evidence_not_crash(tmp_path):
    ex = LocalExecutor(tmp_path)
    r = ex.run_script("echo before; exit 3")
    assert not r.ok
    assert r.exit_code == 3
    assert "before" in r.log


def test_run_script_timeout(tmp_path):
    ex = LocalExecutor(tmp_path)
    r = ex.run_script("sleep 30", timeout=1)
    assert not r.ok
    assert r.exit_code == 124


def test_server_lifecycle(tmp_path):
    (tmp_path / "index.html").write_text("<h1>ok</h1>", encoding="utf-8")
    cfg = ProofConfig(
        dev="python3 -m http.server 8931 --bind 127.0.0.1",
        port=8931,
        ready_path="/",
        ready_timeout=15,
    )
    ex = LocalExecutor(tmp_path)
    handle = ex.start_server(cfg)
    try:
        import urllib.request

        with urllib.request.urlopen("http://127.0.0.1:8931/", timeout=3) as r:
            assert r.status == 200
            assert b"ok" in r.read()
    finally:
        ex.stop_server(handle)
    # port should be free again
    time.sleep(0.3)
    with pytest.raises(Exception):
        urllib.request.urlopen("http://127.0.0.1:8931/", timeout=1)


def test_make_executor_auto_falls_back_to_local(tmp_path, monkeypatch):
    from proof import sandbox as sb

    monkeypatch.setattr(sb, "docker_available", lambda: False)

    class S:
        executor = "auto"
        docker_image = "x"

    ex = make_executor(S(), tmp_path)
    assert isinstance(ex, LocalExecutor)


def test_make_executor_env_local(tmp_path):
    class S:
        executor = "local"
        docker_image = "x"

    assert isinstance(make_executor(S(), tmp_path), LocalExecutor)
