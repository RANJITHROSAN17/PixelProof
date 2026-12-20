"""GitHub webhook server (optional).

Receive `pull_request` events, verify the HMAC signature, and kick off a
Proof review in the background. For demos, expose it with:
    cloudflared tunnel --url http://localhost:8080
or run Proof via the bundled GitHub Actions workflow instead (no server
needed — see .github/workflows/proof.yml).

Requires: pip install -e ".[server]"
"""

from __future__ import annotations

import hashlib
import hmac

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request

from .config import Settings

app = FastAPI(title="Proof webhook", version="0.1.0")


def _verify(secret: str, body: bytes, signature: str | None) -> None:
    if not signature:
        raise HTTPException(status_code=401, detail="missing signature")
    expected = "sha256=" + hmac.new(
        secret.encode(), body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=401, detail="bad signature")


def _run_review(owner: str, repo: str, number: int) -> None:
    from .orchestrator import review_pr

    settings = Settings.from_env()
    try:
        review_pr(settings, owner, repo, number, post=True)
    except Exception as e:  # noqa: BLE001 — log and move on
        print(f"[proof] review failed for {owner}/{repo}#{number}: {e}")


@app.post("/webhook")
async def webhook(
    request: Request,
    background: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
):
    settings = Settings.from_env()
    body = await request.body()
    _verify(settings.webhook_secret, body, x_hub_signature_256)

    if x_github_event != "pull_request":
        return {"ok": True, "ignored": x_github_event}

    payload = await request.json()
    action = payload.get("action")
    if action not in ("opened", "synchronize", "reopened"):
        return {"ok": True, "ignored": action}

    pr = payload.get("pull_request", {})
    number = pr.get("number")
    repo = (payload.get("repository") or {}).get("full_name", "")
    owner, _, name = repo.partition("/")
    if not (owner and name and number):
        raise HTTPException(status_code=400, detail="bad payload")

    background.add_task(_run_review, owner, name, number)
    return {"ok": True, "queued": f"{owner}/{name}#{number}"}


@app.get("/healthz")
async def healthz():
    return {"ok": True, "service": "proof"}
