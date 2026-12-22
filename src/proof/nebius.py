"""Nebius Token Factory client — EVERY model call in Proof goes through here.

- Endpoint : https://api.tokenfactory.nebius.com/v1/  (OpenAI-compatible)
- Model    : nvidia/Nemotron-3.5-Super-VL (120B total / 12B active, vision + reasoning + tool use)
- Auth     : NEBIUS_API_KEY bearer token

No third-party routers, no fallback providers — the hackathon requires
hosted inference to call the Token Factory API directly, and that is
exactly what this module does.
"""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI

# Pricing per 1M tokens (Nebius Token Factory public endpoint, Dec 2026).
# Used only for the transparent cost report printed with every review.
MODEL_PRICING: dict[str, tuple[float, float]] = {
    "nvidia/Nemotron-3.5-Super-VL": (0.30, 0.90),
}

DEFAULT_MODEL = "nvidia/Nemotron-3.5-Super-VL"
DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"


@dataclass
class UsageReport:
    """Cumulative token usage + estimated cost for one Proof run."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model: str = ""
    elapsed_s: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "estimated_cost_usd": round(self.cost_usd, 6),
            "elapsed_s": round(self.elapsed_s, 2),
        }

    def line(self) -> str:
        return (
            f"{self.model}: {self.calls} call(s), "
            f"{self.input_tokens} in / {self.output_tokens} out tokens, "
            f"~${self.cost_usd:.4f}, {self.elapsed_s:.1f}s"
        )


def parse_json_block(text: str) -> dict[str, Any]:
    """Extract a JSON object from a model reply, tolerating code fences
    and stray prose. Nemotron sometimes wraps JSON in ```json fences."""
    text = text.strip()
    if not text:
        raise ValueError("Empty model response")
    # strip code fences
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # first {...} block
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError(f"No JSON object found in response: {text[:200]!r}")


class NebiusClient:
    """Thin wrapper around the OpenAI SDK pointed at Nebius Token Factory."""

    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
    ) -> None:
        if not api_key:
            raise ValueError("Nebius API key is required")
        self.client = OpenAI(base_url=base_url, api_key=api_key)
        self.model = model
        self.usage = UsageReport(model=model)
        price_in, price_out = MODEL_PRICING.get(model, (0.30, 0.90))
        self._price_in = price_in
        self._price_out = price_out

    # ------------------------------------------------------------------ #
    def list_models(self) -> list[str]:
        """GET /v1/models — handy for `proof smoke` to prove connectivity."""
        return [m.id for m in self.client.models.list()]

    # ------------------------------------------------------------------ #
    def review(
        self,
        prompt: str,
        images: list[Path] | None = None,
        max_tokens: int = 8192,
    ) -> dict[str, Any]:
        """One vision+reasoning call: text prompt plus screenshot images.

        Nemotron 3.5 Super VL reasons before answering; we give it a
        generous max_tokens budget so thinking doesn't starve the answer
        (finish_reason=length pitfall documented by Nebius).
        """
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for path in images or []:
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            suffix = path.suffix.lower().lstrip(".") or "png"
            mime = "jpeg" if suffix in ("jpg", "jpeg") else suffix
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:image/{mime};base64,{b64}"},
                }
            )

        messages = [{"role": "user", "content": content}]
        started = time.perf_counter()

        # JSON mode first; fall back to plain mode only when the endpoint
        # rejects the format or the failure is transient. Auth/client
        # errors fail fast with an actionable message — a bad key must
        # never be retried as if it were a format quirk.
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=0,
                response_format={"type": "json_object"},
            )
        except Exception as first_err:
            status = getattr(first_err, "status_code", None)
            detail = str(first_err).lower()
            if status in (401, 403):
                raise RuntimeError(
                    f"Nebius rejected the API key (HTTP {status}). "
                    "The NEBIUS_API_KEY secret is wrong, expired, or revoked — "
                    "re-set it under Settings → Secrets and variables → Actions."
                ) from first_err
            if status is not None and 400 <= status < 500 and not any(
                needle in detail
                for needle in ("response_format", "json_object", "unsupported")
            ):
                raise RuntimeError(
                    f"Nebius request failed (HTTP {status}): {first_err}"
                ) from first_err
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=0,
            )

        elapsed = time.perf_counter() - started
        choice = resp.choices[0]
        text = choice.message.content or ""
        if not text.strip() and getattr(choice.message, "reasoning_content", None):
            # thinking-only reply: budget was too small — surface clearly
            raise RuntimeError(
                "Model returned reasoning only (empty content). "
                "Increase max_tokens."
            )

        result = parse_json_block(text)

        usage = resp.usage
        in_tok = getattr(usage, "prompt_tokens", 0) or 0
        out_tok = getattr(usage, "completion_tokens", 0) or 0
        self.usage.calls += 1
        self.usage.input_tokens += in_tok
        self.usage.output_tokens += out_tok
        self.usage.cost_usd += (
            in_tok * self._price_in + out_tok * self._price_out
        ) / 1_000_000
        self.usage.elapsed_s += elapsed
        return result

    # ------------------------------------------------------------------ #
    def complete(self, prompt: str, max_tokens: int = 2048) -> str:
        """Plain text completion (smoke tests / small utilities).

        Nemotron 3.x *thinks by default* — reasoning tokens are billed as
        output and can swallow a small max_tokens budget, returning empty
        content with finish_reason=length (documented Nebius pitfall).
        For utility calls we disable thinking explicitly; if the endpoint
        rejects the kwarg we retry without it.
        """
        # vLLM-style body field; must ride in extra_body (verified live:
        # plain kwarg raises TypeError, extra_body returns PROOF_OK in 4 tok)
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=max_tokens,
            temperature=0,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )

        usage = resp.usage
        if usage:
            self.usage.calls += 1
            self.usage.input_tokens += usage.prompt_tokens or 0
            self.usage.output_tokens += usage.completion_tokens or 0
        choice = resp.choices[0]
        text = (choice.message.content or "").strip()
        if not text:
            reasoning = getattr(choice.message, "reasoning_content", None)
            if reasoning:
                raise RuntimeError(
                    f"model returned reasoning only (finish_reason="
                    f"{choice.finish_reason}). Increase max_tokens or "
                    f"keep enable_thinking=False."
                )
            raise RuntimeError(
                f"empty completion (finish_reason={choice.finish_reason})"
            )
        return text
