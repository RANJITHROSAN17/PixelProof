"""Zero-key offline path: the pipeline must always be demonstrable,
but the mock must be explicitly labeled (never passed off as live)."""
from dataclasses import replace

from proof.cli import resolve_local_neb
from proof.config import Settings
from proof.mock import MockNebius


def _settings(**over):
    return replace(Settings.from_env(), **over)


def test_no_key_falls_back_to_labeled_mock():
    neb, mode = resolve_local_neb(_settings(nebius_api_key=""), mock=False)
    assert isinstance(neb, MockNebius)
    assert "fallback" in mode and "NEBIUS_API_KEY" in mode


def test_mock_flag_forces_mock_even_with_key():
    neb, mode = resolve_local_neb(_settings(), mock=True)
    assert isinstance(neb, MockNebius)
    assert mode == "mock (--mock)"


def test_key_present_uses_live_path():
    neb, mode = resolve_local_neb(_settings(nebius_api_key="sk-test"), mock=False)
    assert neb is None
    assert mode == "live"
