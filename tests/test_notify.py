"""Composio notify — honest skip/fail semantics, no network in tests."""

import json

import pytest

from proof import notify


class FakeTools:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def execute(self, action, **kwargs):
        self.calls.append((action, kwargs))
        if self.error:
            raise self.error
        return self.response


class FakeClient:
    def __init__(self, response=None, error=None):
        self.tools = FakeTools(response=response, error=error)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("COMPOSIO_API_KEY", "COMPOSIO_ACTION", "COMPOSIO_CHANNEL",
                "COMPOSIO_ARGS", "COMPOSIO_USER_ID"):
        monkeypatch.delenv(var, raising=False)


def test_skips_without_key():
    out = notify.notify_review("owner/repo", 3, "changes requested")
    assert out["status"] == "skipped"
    assert "COMPOSIO_API_KEY" in out["reason"]


def test_skips_without_package(monkeypatch):
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_test")

    def boom():
        raise ImportError("no composio")

    monkeypatch.setattr(notify, "_load_client_class", boom)
    out = notify.notify_review("owner/repo", 3, "approved")
    assert out["status"] == "skipped"
    assert "not installed" in out["reason"]


def test_build_message_with_url_and_issues():
    msg = notify.build_message("o/r", 7, "approved", "https://x/pull/7", issues=2)
    assert msg == "PixelProof approved · o/r#7 · 2 issues raised — https://x/pull/7"


def test_default_arguments_use_channel_and_message(monkeypatch):
    monkeypatch.setenv("COMPOSIO_CHANNEL", "#reviews")
    args = notify.build_arguments("hello", "u", "approved", "o/r", 1)
    assert args == {"channel": "#reviews", "text": "hello"}


def test_custom_args_json_with_placeholders(monkeypatch):
    monkeypatch.setenv(
        "COMPOSIO_ARGS",
        json.dumps({"channel": "#pr", "text": "{verdict} {slug}#{pr} {url}"}),
    )
    args = notify.build_arguments("m", "https://u", "approved", "o/r", 12)
    assert args["text"] == "approved o/r#12 https://u"
    assert args["channel"] == "#pr"


def test_invalid_args_json_fails_honestly(monkeypatch):
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_test")
    monkeypatch.setenv("COMPOSIO_ARGS", "{not json")
    out = notify.notify_review("o/r", 1, "approved")
    assert out["status"] == "failed"
    assert "COMPOSIO_ARGS" in out["reason"]


def test_sent_path(monkeypatch):
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_test")
    fake = FakeClient(response={"successful": True, "data": {"ok": 1}})
    monkeypatch.setattr(notify, "_load_client_class", lambda: (lambda **kw: fake))
    out = notify.notify_review("o/r", 3, "changes requested", review_url="https://u", issues=1)
    assert out["status"] == "sent"
    action, kwargs = fake.tools.calls[0]
    assert action == "SLACK_SEND_MESSAGE"
    assert kwargs["user_id"] == "pixelproof"
    assert "changes requested" in kwargs["arguments"]["text"]
    assert kwargs["dangerously_skip_version_check"] is True


def test_no_connected_account_is_honest_skip(monkeypatch):
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_test")
    fake = FakeClient(response={"successful": False, "error": "No connected account found"})
    monkeypatch.setattr(notify, "_load_client_class", lambda: (lambda **kw: fake))
    out = notify.notify_review("o/r", 3, "approved")
    assert out["status"] == "skipped"
    assert "connect it in the Composio dashboard" in out["reason"]


def test_never_raises_on_client_exception(monkeypatch):
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_test")
    fake = FakeClient(error=RuntimeError("network down"))
    monkeypatch.setattr(notify, "_load_client_class", lambda: (lambda **kw: fake))
    out = notify.notify_review("o/r", 3, "approved")
    assert out["status"] == "failed"
    assert "network down" in out["reason"]


def test_custom_action_and_user(monkeypatch):
    monkeypatch.setenv("COMPOSIO_API_KEY", "ak_test")
    monkeypatch.setenv("COMPOSIO_ACTION", "GMAIL_SEND_EMAIL")
    monkeypatch.setenv("COMPOSIO_USER_ID", "judge-1")
    fake = FakeClient(response={"successful": True})
    monkeypatch.setattr(notify, "_load_client_class", lambda: (lambda **kw: fake))
    out = notify.notify_review("o/r", 3, "approved")
    assert out["status"] == "sent"
    action, kwargs = fake.tools.calls[0]
    assert action == "GMAIL_SEND_EMAIL"
    assert kwargs["user_id"] == "judge-1"
