"""Environment-driven configuration. All secrets come from env / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:  # optional: loads .env if python-dotenv is installed
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass(frozen=True)
class Settings:
    # Nebius Token Factory — the beating heart of Proof (Parth rule #3)
    nebius_api_key: str
    nebius_base_url: str
    nebius_model: str

    # GitHub
    github_token: str

    # Tavily (dependency advisory evidence — Best Use of Tavily)
    tavily_api_key: str

    # Webhook server
    webhook_secret: str
    port: int

    # Optional remote executor (Nebius AI Cloud VM)
    ssh_host: str
    ssh_user: str
    ssh_key_path: str

    # Sandbox defaults
    docker_image: str
    artifacts_branch: str
    executor: str  # auto | local | docker

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            nebius_api_key=_env("NEBIUS_API_KEY"),
            nebius_base_url=_env(
                "NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1/"
            ).rstrip("/")
            + "/",
            nebius_model=_env("NEBIUS_MODEL", "nvidia/Nemotron-3.5-Super-VL"),
            github_token=_env("GITHUB_TOKEN"),
            tavily_api_key=_env("TAVILY_API_KEY"),
            webhook_secret=_env("WEBHOOK_SECRET"),
            port=int(_env("PORT", "8080")),
            ssh_host=_env("PROOF_SSH_HOST"),
            ssh_user=_env("PROOF_SSH_USER"),
            ssh_key_path=_env("PROOF_SSH_KEY_PATH"),
            docker_image=_env(
                "PROOF_DOCKER_IMAGE",
                "mcr.microsoft.com/playwright:v1.49.0-jammy",
            ),
            artifacts_branch=_env("PROOF_ARTIFACTS_BRANCH", "proof-artifacts"),
            executor=_env("PROOF_EXECUTOR", "auto"),  # auto|local|docker|ssh
        )

    def require_nebius(self) -> None:
        if not self.nebius_api_key:
            raise SystemExit(
                "NEBIUS_API_KEY is missing. Create one at "
                "https://tokenfactory.nebius.com → Profile → API Keys, "
                "then put it in .env (see .env.example)."
            )

    def require_github(self) -> None:
        if not self.github_token:
            raise SystemExit(
                "GITHUB_TOKEN is missing. Create a PAT with repo scope "
                "and put it in .env (see .env.example)."
            )


def repo_root() -> Path:
    """Workspace root of the Proof checkout."""
    return Path(__file__).resolve().parents[2]
