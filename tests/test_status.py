"""Merge-gating commit status: verdict mapping, payload, best-effort contract."""
from dataclasses import replace

from proof.config import Settings
from proof.github import STATUS_CONTEXT, post_commit_status, status_state


def _settings():
    return replace(Settings.from_env(), github_token="test-token")


class _OK:
    def raise_for_status(self):
        pass


def test_status_state_mapping():
    assert status_state("request_changes") == ("failure", "changes requested")
    assert status_state("changes_requested") == ("failure", "changes requested")
    assert status_state("approve") == ("success", "approve")
    assert status_state("comment") == ("success", "comment")
    assert status_state("") == ("success", "comment")
    assert status_state(None) == ("success", "comment")


def test_payload_shape_and_cap(monkeypatch):
    captured = {}

    def fake_post(url, **kw):
        captured.update(url=url, **kw)
        return _OK()

    monkeypatch.setattr("proof.github.httpx.post", fake_post)
    desc = post_commit_status(
        _settings(), "own", "repo", "abc123", "request_changes",
        issues=3, visual=1, cost_usd=0.002, target_url="https://x/review",
    )
    assert captured["url"].endswith("/repos/own/repo/commits/abc123/status")
    payload = captured["json"]
    assert payload["state"] == "failure"
    assert payload["context"] == STATUS_CONTEXT == "proof/visual-review"
    assert payload["target_url"] == "https://x/review"
    assert len(payload["description"]) <= 140
    assert "3 issues" in payload["description"]
    assert "(1 visual)" in payload["description"]
    assert "~$0.0020" in payload["description"]
    assert desc == payload["description"]


def test_never_raises_on_network_failure(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("rate limited")

    monkeypatch.setattr("proof.github.httpx.post", boom)
    assert post_commit_status(_settings(), "o", "r", "sha", "approve") == ""
