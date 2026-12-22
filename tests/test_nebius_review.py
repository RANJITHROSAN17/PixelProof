"""NebiusClient.review() retry policy: auth errors fail fast with an
actionable message; only format-unsupported or transient failures retry
without response_format."""

from types import SimpleNamespace

import pytest

from proof import nebius as neb_mod
from proof.nebius import NebiusClient


class FakeAPIError(Exception):
    def __init__(self, message, status_code):
        super().__init__(message)
        self.status_code = status_code


class _FakeResponse:
    def __init__(self, content):
        self.choices = [
            SimpleNamespace(
                message=SimpleNamespace(content=content, reasoning_content=None),
                finish_reason="stop",
            )
        ]
        self.usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5)


class FakeClient:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def make_client(monkeypatch):
    def _make(outcomes):
        client = FakeClient(outcomes)
        monkeypatch.setattr(neb_mod, "OpenAI", lambda **kw: client)
        return (
            NebiusClient(api_key="sk-test", base_url="https://x/v1/", model="m"),
            client,
        )

    return _make


def test_401_fails_fast_with_actionable_message(make_client):
    neb, client = make_client([FakeAPIError("Incorrect API key provided", 401)])
    with pytest.raises(RuntimeError, match="NEBIUS_API_KEY"):
        neb.review("hello")
    assert len(client.calls) == 1  # never retried as if it were a format quirk


def test_403_fails_fast(make_client):
    neb, client = make_client([FakeAPIError("Forbidden", 403)])
    with pytest.raises(RuntimeError, match="HTTP 403"):
        neb.review("hello")
    assert len(client.calls) == 1


def test_other_4xx_fails_fast(make_client):
    neb, client = make_client([FakeAPIError("bad request", 400)])
    with pytest.raises(RuntimeError, match="HTTP 400"):
        neb.review("hello")
    assert len(client.calls) == 1


def test_format_unsupported_retries_without_response_format(make_client):
    neb, client = make_client(
        [
            FakeAPIError("response_format json_object is not supported", 400),
            _FakeResponse('{"verdict": "ok"}'),
        ]
    )
    assert neb.review("hello") == {"verdict": "ok"}
    assert len(client.calls) == 2
    assert "response_format" in client.calls[0]
    assert "response_format" not in client.calls[1]


def test_5xx_retries_without_response_format(make_client):
    neb, client = make_client(
        [
            FakeAPIError("server error", 503),
            _FakeResponse('{"verdict": "ok"}'),
        ]
    )
    assert neb.review("hello") == {"verdict": "ok"}
    assert len(client.calls) == 2


def test_happy_path_uses_json_mode_once(make_client):
    neb, client = make_client([_FakeResponse('{"verdict": "ok"}')])
    assert neb.review("hello") == {"verdict": "ok"}
    assert len(client.calls) == 1
    assert client.calls[0]["response_format"] == {"type": "json_object"}
