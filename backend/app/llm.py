"""LLM access layer.

* Groq and Gemini are reached through their OpenAI-compatible endpoints (free tiers).
* Every call is metered (tokens, latency) into the active UsageMeter so each run can report cost/time.
* There is deliberately NO silent provider fallback: a single evaluation must use one model,
  otherwise the comparison between systems would be confounded.
* "mock" is an offline stand-in used only to verify the plumbing without a key.
"""
from __future__ import annotations

import asyncio
import random
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Optional

from openai import APIStatusError, APITimeoutError, AsyncOpenAI, APIConnectionError, RateLimitError

from .config import PROVIDERS, cfg


@dataclass
class LLMResponse:
    text: str
    prompt_tokens: int
    completion_tokens: int
    latency: float
    provider: str
    model: str


@dataclass
class UsageMeter:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    llm_seconds: float = 0.0
    retries: int = 0

    def add(self, r: LLMResponse) -> None:
        self.calls += 1
        self.prompt_tokens += r.prompt_tokens
        self.completion_tokens += r.completion_tokens
        self.llm_seconds += r.latency

    def cost_usd(self) -> float:
        return (self.prompt_tokens * cfg.price_in + self.completion_tokens * cfg.price_out) / 1_000_000

    def snapshot(self) -> dict[str, Any]:
        return {
            "llm_calls": self.calls,
            "tokens_in": self.prompt_tokens,
            "tokens_out": self.completion_tokens,
            "notional_cost_usd": round(self.cost_usd(), 6),
            "llm_seconds": round(self.llm_seconds, 3),
            "retries": self.retries,
        }


current_meter: ContextVar[Optional[UsageMeter]] = ContextVar("current_meter", default=None)

_sem: dict[int, asyncio.Semaphore] = {}


def _semaphore() -> asyncio.Semaphore:
    loop_id = id(asyncio.get_running_loop())
    if loop_id not in _sem:
        _sem[loop_id] = asyncio.Semaphore(max(1, cfg.concurrency))
    return _sem[loop_id]


def reset_semaphore() -> None:
    _sem.clear()


class LLMError(RuntimeError):
    pass


class LLM:
    async def complete(
        self,
        system: str,
        user: str,
        *,
        tag: str,
        payload: Optional[dict] = None,
        json_mode: bool = True,
        temperature: Optional[float] = None,
        max_tokens: int = 1800,
    ) -> LLMResponse:
        provider = cfg.resolved_provider()
        meter = current_meter.get()
        if provider == "mock":
            from .mock_llm import mock_complete

            t0 = time.perf_counter()
            await asyncio.sleep(0.02)
            text = mock_complete(tag, payload or {})
            resp = LLMResponse(
                text=text,
                prompt_tokens=max(1, (len(system) + len(user)) // 4),
                completion_tokens=max(1, len(text) // 4),
                latency=time.perf_counter() - t0,
                provider="mock",
                model="offline-simulation",
            )
            if meter:
                meter.add(resp)
            return resp

        model = cfg.model_for(provider)
        client = AsyncOpenAI(
            api_key=cfg.key_for(provider),
            base_url=PROVIDERS[provider]["base_url"],
            timeout=90,
            max_retries=0,
        )
        temp = cfg.temperature if temperature is None else temperature
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        use_json = json_mode
        last_err: Exception | None = None
        async with _semaphore():
            for attempt in range(6):
                t0 = time.perf_counter()
                try:
                    kwargs: dict[str, Any] = dict(
                        model=model, messages=messages, temperature=temp, max_tokens=max_tokens
                    )
                    if use_json:
                        kwargs["response_format"] = {"type": "json_object"}
                    r = await client.chat.completions.create(**kwargs)
                    choice = r.choices[0].message.content or ""
                    usage = r.usage
                    resp = LLMResponse(
                        text=choice,
                        prompt_tokens=getattr(usage, "prompt_tokens", 0) or len(user) // 4,
                        completion_tokens=getattr(usage, "completion_tokens", 0) or len(choice) // 4,
                        latency=time.perf_counter() - t0,
                        provider=provider,
                        model=model,
                    )
                    if meter:
                        meter.add(resp)
                    return resp
                except RateLimitError as e:
                    last_err = e
                    wait = _retry_after(e) or min(2 ** attempt * 2, 40)
                except APIStatusError as e:
                    last_err = e
                    if e.status_code == 400 and use_json:
                        use_json = False  # model/provider rejected JSON mode; fall back to prompt-only JSON
                        continue
                    if e.status_code in (401, 403):
                        raise LLMError(f"{provider} rejected the API key (HTTP {e.status_code}). Check Settings.") from e
                    if e.status_code == 404:
                        raise LLMError(f"Model '{model}' not found on {provider}. Pick a valid model in Settings.") from e
                    if e.status_code < 500 and e.status_code != 429:
                        raise LLMError(f"{provider} error HTTP {e.status_code}: {e.message}") from e
                    wait = min(2 ** attempt * 2, 30)
                except (APITimeoutError, APIConnectionError) as e:
                    last_err = e
                    wait = min(2 ** attempt * 2, 30)
                if meter:
                    meter.retries += 1
                await asyncio.sleep(wait + random.random())
        raise LLMError(f"{provider} failed after retries: {last_err}")


def _retry_after(e: Exception) -> Optional[float]:
    try:
        h = e.response.headers  # type: ignore[attr-defined]
        v = h.get("retry-after")
        if v:
            return min(float(v), 60.0)
    except Exception:
        return None
    return None


llm = LLM()


async def list_models(provider: str) -> list[str]:
    """Ask the provider which models this key can use (lets the UI avoid stale model names)."""
    if provider not in PROVIDERS:
        return []
    key = cfg.key_for(provider)
    if not key:
        raise LLMError(f"No API key set for {provider}.")
    client = AsyncOpenAI(api_key=key, base_url=PROVIDERS[provider]["base_url"], timeout=30, max_retries=0)
    try:
        res = await client.models.list()
    except APIStatusError as e:
        raise LLMError(f"{provider} returned HTTP {e.status_code}: {e.message}") from e
    except Exception as e:  # noqa: BLE001
        raise LLMError(f"Could not reach {provider}: {e}") from e
    ids = sorted({m.id.replace("models/", "") for m in res.data})
    return ids
