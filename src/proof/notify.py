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

Follow-up issues (Best Use of Composio — "turn findings into a GitHub issue"):
  PROOF_FOLLOWUP_ISSUE=1  — opt-in: after a request_changes review, create a
                            tracking issue with the findings via Composio's
                            GitHub toolkit (GITHUB_CREATE_ISSUE). Off by
                            default so repos are never spammed; same honest
                            skip/fail contract as the notification path.
  COMPOSIO_ISSUE_ACTION   — override the tool slug.
  COMPOSIO_ISSUE_ARGS     — JSON object overriding the arguments; string
                            values support {title} {body} {slug} {pr}
                            {verdict} {url}.
"""

from __future__ import annotations

import json
import os

DEFAULT_ACTION = "SLACK_SEND_MESSAGE"
DEFAULT_ISSUE_ACTION = "GITHUB_CREATE_ISSUE"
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


# ---------------------------------------------------------------------- #
def build_followup_issue(
    slug: str,
    pr: int | str,
    verdict: str,
    review_url: str = "",
    findings: list | None = None,
) -> tuple[str, str]:
    """(title, body) for the tracking issue — review findings become work."""
    findings = findings or []
    n = len(findings)
    title = f"[Proof] {slug}#{pr}: {n} finding{'s' if n != 1 else ''} to fix ({verdict})"
    lines = [
        f"Opened automatically by PixelProof after a **{verdict}** review of "
        f"{slug}#{pr}. Each finding cites its evidence — fix them, then re-run "
        "the review.",
        "",
    ]
    for i, f in enumerate(findings[:20], 1):
        if not isinstance(f, dict):
            continue
        sev = str(f.get("severity", "?")).upper()
        file_hint = f.get("file") or "repo-wide"
        lines.append(f"{i}. **[{sev}] {f.get('title', 'finding')}** — `{file_hint}`")
        if f.get("evidence"):
            lines.append(f"   - evidence: {f['evidence']}")
        if f.get("suggestion"):
            lines.append(f"   - fix: {f['suggestion']}")
    if review_url:
        lines += ["", f"Full review with visuals and cost: {review_url}"]
    return title, "\n".join(lines)


def create_followup_issue(
    slug: str,
    pr: int | str,
    verdict: str,
    review_url: str = "",
    findings: list | None = None,
) -> dict:
    """Opt-in: turn request_changes findings into a GitHub issue via
    Composio's GitHub toolkit. Never raises; returns the status dict:
    {"status": "sent" | "skipped" | "failed", "reason": str}."""
    action = DEFAULT_ISSUE_ACTION
    user_id = DEFAULT_USER_ID
    try:
        if os.environ.get("PROOF_FOLLOWUP_ISSUE", "").strip().lower() not in ("1", "true", "yes"):
            return {"status": "skipped", "reason": "PROOF_FOLLOWUP_ISSUE not enabled"}
        v = (verdict or "").strip().lower().replace("_", " ")
        if v not in ("request changes", "changes requested"):
            return {"status": "skipped", "reason": f"verdict {verdict!r} — issues only for change requests"}
        if not findings:
            return {"status": "skipped", "reason": "no findings to track"}
        key = os.environ.get("COMPOSIO_API_KEY", "").strip()
        if not key:
            return {"status": "skipped", "reason": "COMPOSIO_API_KEY not set"}
        try:
            client_class = _load_client_class()
        except ImportError:
            return {"status": "skipped", "reason": "composio package not installed (pip install composio)"}

        title, body = build_followup_issue(slug, pr, verdict, review_url, findings)
        action = (os.environ.get("COMPOSIO_ISSUE_ACTION", "").strip() or DEFAULT_ISSUE_ACTION).upper()
        user_id = os.environ.get("COMPOSIO_USER_ID", "").strip() or DEFAULT_USER_ID

        raw = os.environ.get("COMPOSIO_ISSUE_ARGS", "").strip()
        if raw:
            try:
                template = json.loads(raw)
            except ValueError as exc:
                return {"status": "failed", "reason": f"COMPOSIO_ISSUE_ARGS is not valid JSON: {exc}"}
            if not isinstance(template, dict):
                return {"status": "failed", "reason": "COMPOSIO_ISSUE_ARGS must be a JSON object"}
            arguments = {
                key_: str(value).format(
                    title=title, body=body, slug=slug, pr=pr, verdict=verdict, url=review_url
                )
                for key_, value in template.items()
            }
        else:
            owner, _, repo = slug.partition("/")
            arguments = {"title": title, "body": body, "owner": owner, "repo": repo}

        toolkit = action.split("_")[0].lower()  # GITHUB_CREATE_ISSUE -> github
        client = client_class(api_key=key, toolkit_versions={toolkit: "latest"})
        result = client.tools.execute(
            action,
            user_id=user_id,
            arguments=arguments,
            dangerously_skip_version_check=True,
        )
        if isinstance(result, dict):
            if result.get("successful"):
                return {"status": "sent", "reason": f"{action} created in {slug} for user {user_id}"}
            detail = str(result.get("error") or result.get("data") or result)[:400]
            return _classify(detail, action, user_id, toolkit)
        return {"status": "failed", "reason": f"unexpected response type: {type(result).__name__}"}
    except Exception as exc:  # noqa: BLE001 — follow-up must never kill the run
        return _classify(str(exc)[:400], action, user_id, action.split("_")[0].lower())
