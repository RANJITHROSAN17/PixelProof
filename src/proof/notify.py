"""Optional post-review notification through Composio (server-side only).

After a review posts, PixelProof can push the verdict to a connected app
(Slack, Gmail, Linear, …) via Composio's tools API. Same guardrail as the
Tavily advisory step: missing key, missing package, or a missing connected
account degrades to an honest skip/fail line in the run log — nothing
silently pretends it ran. The key never leaves the server (Actions secret
or local env); it is never sent to the browser.

Configuration (all optional):
  COMPOSIO_API_KEY   — required to send; without it the step skips.
  COMPOSIO_ACTION    — tool slug, default SLACK_SEND_MESSAGE.
  COMPOSIO_CHANNEL   — default channel for the default action, "#general".
  COMPOSIO_ARGS      — JSON object overriding the arguments; string values
                       support {message} {url} {verdict} {slug} {pr}.
  COMPOSIO_USER_ID   — Composio user id the account is connected under,
                       default "pixelproof".
"""

from __future__ import annotations

import json
import os

DEFAULT_ACTION = "SLACK_SEND_MESSAGE"
DEFAULT_USER_ID = "pixelproof"


def build_message(slug: str, pr: int | str, verdict: str, review_url: str = "", issues: int | None = None) -> str:
    parts = [f"PixelProof {verdict}", f"{slug}#{pr}"]
    if issues:
        parts.append(f"{issues} issue{'s' if issues != 1 else ''} raised")
    message = " · ".join(parts)
    if review_url:
        message += f" — {review_url}"
    return message


def build_arguments(message: str, review_url: str, verdict: str, slug: str, pr) -> dict:
    raw = os.environ.get("COMPOSIO_ARGS", "").strip()
    if raw:
        try:
            template = json.loads(raw)
        except ValueError as exc:
            raise ValueError(f"COMPOSIO_ARGS is not valid JSON: {exc}") from exc
        if not isinstance(template, dict):
            raise ValueError("COMPOSIO_ARGS must be a JSON object")
        return {
            key: str(value).format(
                message=message, url=review_url, verdict=verdict, slug=slug, pr=pr
            )
            for key, value in template.items()
        }
    channel = os.environ.get("COMPOSIO_CHANNEL", "#general").strip() or "#general"
    return {"channel": channel, "text": message}


def _load_client_class():
    """Lazy import so the package stays an optional dependency."""
    from composio import Composio  # noqa: PLC0415 — optional extra

    return Composio


def notify_review(slug: str, pr, verdict: str, review_url: str = "", issues: int | None = None) -> dict:
    """Send one notification. Never raises; always returns a status dict:
    {"status": "sent" | "skipped" | "failed", "reason": str}.
    """
    action = DEFAULT_ACTION
    user_id = DEFAULT_USER_ID
    try:
        key = os.environ.get("COMPOSIO_API_KEY", "").strip()
        if not key:
            return {"status": "skipped", "reason": "COMPOSIO_API_KEY not set"}

        action = (os.environ.get("COMPOSIO_ACTION", "").strip() or DEFAULT_ACTION).upper()
        user_id = os.environ.get("COMPOSIO_USER_ID", "").strip() or DEFAULT_USER_ID

        try:
            client_class = _load_client_class()
        except ImportError:
            return {"status": "skipped", "reason": "composio package not installed (pip install composio)"}

        message = build_message(slug, pr, verdict, review_url, issues)
        try:
            arguments = build_arguments(message, review_url, verdict, slug, pr)
        except ValueError as exc:
            return {"status": "failed", "reason": str(exc)}

        toolkit = action.split("_")[0].lower()
        client = client_class(api_key=key, toolkit_versions={toolkit: "latest"})
        result = client.tools.execute(
            action,
            user_id=user_id,
            arguments=arguments,
            dangerously_skip_version_check=True,
        )

        if isinstance(result, dict):
            if result.get("successful"):
                return {"status": "sent", "reason": f"{action} → user {user_id}"}
            detail = str(result.get("error") or result.get("data") or result)[:400]
            return _classify(detail, action, user_id, toolkit)
        return {"status": "failed", "reason": f"unexpected response type: {type(result).__name__}"}
    except Exception as exc:  # noqa: BLE001 — notify must never kill the run
        return _classify(str(exc)[:400], action, user_id, action.split("_")[0].lower())


def _classify(detail: str, action: str, user_id: str, toolkit: str) -> dict:
    """A missing connected account is pending user setup, not a pipeline failure."""
    if "No connected account" in detail or "no connected account" in detail.lower():
        return {"status": "skipped",
                "reason": f"no {toolkit} account connected for user {user_id} — connect it in the Composio dashboard"}
    return {"status": "failed", "reason": detail}
