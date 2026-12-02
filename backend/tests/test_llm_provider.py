"""Exercises the REAL provider code path (OpenAI-compatible HTTP) against a local stub server:
429 + Retry-After, JSON-mode rejection fallback, usage metering, auth failure, no silent fallback."""
import asyncio
import json
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import config
from app.config import cfg
from app.llm import LLMError, UsageMeter, current_meter, llm, reset_semaphore

state = {"n": 0, "mode": "ok", "formats": []}
stub = FastAPI()


@stub.post("/chat/completions")
async def chat(req: Request):
    body = await req.json()
    state["n"] += 1
    state["formats"].append(body.get("response_format"))
    if state["mode"] == "auth":
        return JSONResponse({"error": {"message": "bad key"}}, status_code=401)
    if state["mode"] == "retry" and state["n"] == 1:
        return JSONResponse({"error": {"message": "rate"}}, status_code=429, headers={"retry-after": "1"})
    if state["mode"] == "nojson" and body.get("response_format"):
        return JSONResponse({"error": {"message": "response_format unsupported"}}, status_code=400)
    return {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": '{"ok": true}'}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 8, "total_tokens": 128}}


@pytest.fixture(scope="module", autouse=True)
def server():
    cfgu = uvicorn.Config(stub, port=9177, log_level="error")
    srv = uvicorn.Server(cfgu)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.1)
    old = (config.PROVIDERS["groq"]["base_url"], cfg.provider, cfg.groq_key)
    config.PROVIDERS["groq"]["base_url"] = "http://127.0.0.1:9177"
    cfg.provider, cfg.groq_key = "groq", "test-key"
    reset_semaphore()
    yield
    config.PROVIDERS["groq"]["base_url"], cfg.provider, cfg.groq_key = old
    srv.should_exit = True


async def call():
    m = UsageMeter()
    tok = current_meter.set(m)
    try:
        r = await llm.complete("sys JSON", "user", tag="t")
    finally:
        current_meter.reset(tok)
    return r, m


async def test_success_metering():
    state.update(n=0, mode="ok", formats=[])
    r, m = await call()
    assert json.loads(r.text) == {"ok": True}
    assert (m.calls, m.prompt_tokens, m.completion_tokens) == (1, 120, 8)
    assert r.provider == "groq" and m.cost_usd() > 0


async def test_rate_limit_retry():
    state.update(n=0, mode="retry", formats=[])
    r, m = await call()
    assert state["n"] == 2 and m.retries == 1 and r.text


async def test_json_mode_fallback():
    state.update(n=0, mode="nojson", formats=[])
    r, _ = await call()
    assert state["formats"][0] == {"type": "json_object"} and state["formats"][1] is None


async def test_auth_error_is_clear_and_not_retried():
    state.update(n=0, mode="auth", formats=[])
    with pytest.raises(LLMError, match="rejected the API key"):
        await call()
    assert state["n"] == 1
