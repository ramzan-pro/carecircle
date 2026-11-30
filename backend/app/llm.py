"""Single LLM client for every agent (PRD §8.2).

All model access goes through here. Agents ask for their agent name; the model comes from config
(AI_MODEL_<AGENT> or the main/fast default). Requests go to the LiteLLM gateway with an
OpenAI-compatible client. With AI_PROVIDER=mock, or no AI_API_KEY, a deterministic mock answer is
used so the app and its tests run offline.
"""
from __future__ import annotations

import base64
import json
import re
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from .config import get_settings

if TYPE_CHECKING:
    from .agents.base import RunTracker

_clients: dict[str, ChatOpenAI] = {}


class LLMError(RuntimeError):
    pass


def _scrub(msg: str) -> str:
    """Remove the gateway address and key from error text shown to users or saved in agent logs."""
    s = get_settings()
    for secret in (s.ai_base_url, s.ai_base_url.split("//")[-1].split("/")[0] if s.ai_base_url else "", s.ai_api_key):
        if secret:
            msg = msg.replace(secret, "<hidden>")
    return msg


def _client(model: str) -> ChatOpenAI:
    s = get_settings()
    if model not in _clients:
        _clients[model] = ChatOpenAI(
            model=model,
            base_url=s.ai_base_url,
            api_key=s.ai_api_key,
            temperature=s.ai_temperature,
            max_tokens=s.ai_max_tokens,
            timeout=s.ai_request_timeout_seconds,
            max_retries=0,  # retries handled below so they are visible in the tool trace
        )
    return _clients[model]


def _parse_json(text: str) -> Any:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
        if start < 0:
            raise
        end = max(text.rfind("}"), text.rfind("]"))
        return json.loads(text[start:end + 1])


def complete_json(
    agent: str,
    system: str,
    user: str,
    tracker: "RunTracker",
    mock: Callable[[], Any],
    images: list[tuple[str, bytes]] | None = None,
    max_tokens: int | None = None,
) -> Any:
    """Ask the agent's model for a JSON answer. Retries, then falls back to the fallback model."""
    s = get_settings()
    if not s.llm_enabled:
        tracker.model = "mock"
        tracker.tool("llm.mock", {"agent": agent}, "deterministic mock answer (AI_PROVIDER=mock or no AI_API_KEY)")
        return mock()

    content: Any = user
    if images:
        content = [{"type": "text", "text": user}] + [
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(b).decode()}"}}
            for mime, b in images
        ]
    messages = [SystemMessage(content=system + "\n\nRespond with JSON only, no prose."), HumanMessage(content=content)]

    primary = s.model_for(agent)
    attempts = [primary] * (s.ai_max_retries + 1)
    if s.fallback_model and s.fallback_model != primary:
        attempts.append(s.fallback_model)

    last_err: Exception | None = None
    for i, model in enumerate(attempts):
        # safety cap: one agent step may not make unlimited model calls (AGENT_MAX_ITERATIONS)
        if getattr(tracker, "llm_calls", 0) >= s.agent_max_iterations:
            tracker.tool("llm.budget", {"limit": s.agent_max_iterations}, "stopped: AI call limit for this step reached")
            raise LLMError(f"AI call limit ({s.agent_max_iterations}) for this step reached")
        if hasattr(tracker, "llm_calls"):
            tracker.llm_calls += 1
        t0 = time.perf_counter()
        try:
            client = _client(model)
            limit = max(max_tokens or 0, s.ai_max_tokens)
            resp = (client.bind(max_tokens=limit) if limit != s.ai_max_tokens else client).invoke(messages)
            usage = getattr(resp, "usage_metadata", None) or {}
            tracker.model = model
            tracker.tokens_in += int(usage.get("input_tokens", 0))
            tracker.tokens_out += int(usage.get("output_tokens", 0))
            finish = (getattr(resp, "response_metadata", None) or {}).get("finish_reason")
            if finish == "length":
                raise LLMError(f"answer cut off at the {limit}-token output limit")
            data = _parse_json(resp.content if isinstance(resp.content, str) else str(resp.content))
            tracker.tool("llm.complete", {"model": model, "attempt": i + 1},
                         f"ok in {int((time.perf_counter() - t0) * 1000)} ms")
            return data
        except Exception as e:  # network, gateway, or JSON error
            last_err = e
            tracker.tool("llm.complete", {"model": model, "attempt": i + 1}, f"error: {type(e).__name__}: {_scrub(str(e))[:200]}")
    raise LLMError(f"All LLM attempts failed: {_scrub(str(last_err))}")


def ping() -> dict:
    """Health check for the configured gateway (used by /api/system/llm)."""
    s = get_settings()
    info = {"provider": s.ai_provider, "gateway_configured": bool(s.ai_base_url), "main_model": s.ai_model_main,
            "fast_model": s.ai_model_fast, "enabled": s.llm_enabled}
    if not s.llm_enabled:
        info["status"] = "mock mode"
        return info
    try:
        r = _client(s.ai_model_fast).invoke([HumanMessage(content="Reply with the word ok.")])
        info["status"] = "ok"
        info["reply"] = str(r.content)[:40]
    except Exception as e:
        info["status"] = f"error: {type(e).__name__}: {_scrub(str(e))[:200]}"
    return info
