from __future__ import annotations

import asyncio
import json
import time
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import data, service, store
from .catalogue import catalogue_payload
from .config import CORS_ORIGINS, PROVIDERS, cfg
from .evaluation import DEFAULT_GOAL, REFERENCE_GOALS, run_evaluation
from .llm import LLMError, UsageMeter, current_meter, list_models, llm, reset_semaphore
from .orchestrator import generate_spec
from .runner import SYSTEM_LABELS, SYSTEMS


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.mark_stale_running()
    data.list_datasets()  # builds the synthetic dataset on first start
    yield


app = FastAPI(title="AgentForge API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])


def mask(k: str) -> str:
    return "" if not k else (k[:4] + "…" + k[-3:] if len(k) > 8 else "set")


def settings_view() -> dict[str, Any]:
    return {
        **service.provider_info(),
        "provider_setting": cfg.provider,
        "groq": {"has_key": bool(cfg.groq_key), "key_hint": mask(cfg.groq_key), "model": cfg.groq_model, "label": PROVIDERS["groq"]["label"]},
        "gemini": {"has_key": bool(cfg.gemini_key), "key_hint": mask(cfg.gemini_key), "model": cfg.gemini_model, "label": PROVIDERS["gemini"]["label"]},
        "temperature": cfg.temperature, "concurrency": cfg.concurrency,
    }


@app.get("/api/health")
def health():
    return {"status": "ok", **service.provider_info()}


@app.get("/api/settings")
def get_settings():
    return settings_view()


class SettingsIn(BaseModel):
    provider: Optional[str] = None
    groq_key: Optional[str] = None
    gemini_key: Optional[str] = None
    groq_model: Optional[str] = None
    gemini_model: Optional[str] = None
    temperature: Optional[float] = Field(default=None, ge=0, le=1)
    concurrency: Optional[int] = Field(default=None, ge=1, le=8)


@app.put("/api/settings")
def put_settings(body: SettingsIn):
    if body.provider is not None:
        if body.provider not in ("auto", "groq", "gemini", "mock"):
            raise HTTPException(400, "provider must be auto, groq, gemini or mock")
        cfg.provider = body.provider
    if body.groq_key is not None:
        cfg.groq_key = body.groq_key.strip()
    if body.gemini_key is not None:
        cfg.gemini_key = body.gemini_key.strip()
    if body.groq_model:
        cfg.groq_model = body.groq_model.strip()
    if body.gemini_model:
        cfg.gemini_model = body.gemini_model.strip()
    if body.temperature is not None:
        cfg.temperature = body.temperature
    if body.concurrency is not None:
        cfg.concurrency = body.concurrency
        reset_semaphore()
    return settings_view()


@app.get("/api/llm/models")
async def models(provider: str):
    try:
        return {"provider": provider, "models": await list_models(provider)}
    except LLMError as e:
        raise HTTPException(400, str(e))


@app.post("/api/llm/test")
async def test_llm():
    info = service.provider_info()
    t0 = time.perf_counter()
    try:
        r = await llm.complete("Reply with JSON only.", 'Return {"ok": true}', tag="ping", payload={})
        return {"ok": True, **info, "latency_s": round(time.perf_counter() - t0, 2), "reply": r.text[:120]}
    except LLMError as e:
        return {"ok": False, **info, "message": str(e)}


@app.get("/api/catalogue")
def catalogue():
    return {**catalogue_payload(), "systems": [{"id": s, "label": SYSTEM_LABELS[s]} for s in SYSTEMS], "reference_goals": REFERENCE_GOALS}


# ------------------------------------------------------------------ datasets
@app.get("/api/datasets")
def datasets():
    return data.list_datasets()


@app.get("/api/datasets/{name}/applications")
def applications(name: str, split: str = "test"):
    try:
        ds = data.load_dataset(name)
    except FileNotFoundError:
        raise HTTPException(404, "dataset not found")
    if split not in ("dev", "test"):
        raise HTTPException(400, "split must be dev or test")
    return [{"id": a["id"], "label": a["label"], "name": a["fields"]["applicant_name"], "loan_amount": a["fields"]["loan_amount"],
             "credit_score": a["fields"]["credit_score"], "purpose": a["fields"]["loan_purpose"]} for a in ds[split]]


@app.get("/api/datasets/{name}/applications/{app_id}")
def application(name: str, app_id: str):
    try:
        ds = data.load_dataset(name)
    except FileNotFoundError:
        raise HTTPException(404, "dataset not found")
    for split in ("dev", "test"):
        for a in ds[split]:
            if a["id"] == app_id:
                return {**a, "split": split}
    raise HTTPException(404, "application not found")


class ImportIn(BaseModel):
    path: str
    n_dev: int = Field(60, ge=4, le=400)
    n_test: int = Field(24, ge=4, le=200)


@app.post("/api/datasets/import-homecredit")
def import_hc(body: ImportIn):
    try:
        ds = data.import_home_credit(body.path, body.n_dev, body.n_test)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except (KeyError, ValueError) as e:
        raise HTTPException(400, f"Could not read file as Home Credit application_train.csv: {e}")
    return {"name": ds["name"], "dev": len(ds["dev"]), "test": len(ds["test"])}


# ------------------------------------------------------------------ orchestrator preview
class PreviewIn(BaseModel):
    goal: str = Field(min_length=5, max_length=500)
    constrained: bool = True


@app.post("/api/orchestrator/preview")
async def preview(body: PreviewIn):
    meter = UsageMeter()
    tok = current_meter.set(meter)
    try:
        gen = await generate_spec(body.goal, constrained=body.constrained)
    except LLMError as e:
        raise HTTPException(502, str(e))
    finally:
        current_meter.reset(tok)
    return {**gen, "metrics": meter.snapshot(), **service.provider_info()}


# ------------------------------------------------------------------ runs
class DocIn(BaseModel):
    name: str
    text: str


class AppRef(BaseModel):
    dataset: str
    id: str


class RunIn(BaseModel):
    system: str = "agentforge"
    goal: str = Field(default=DEFAULT_GOAL, min_length=5, max_length=500)
    documents: list[DocIn] = Field(min_length=1, max_length=8)
    application: Optional[AppRef] = None


@app.post("/api/runs")
async def create_run(body: RunIn):
    if body.system not in SYSTEMS:
        raise HTTPException(400, f"system must be one of {SYSTEMS}")
    docs = [d.model_dump() for d in body.documents]
    truth, app_id = None, None
    if body.application:
        try:
            ds = data.load_dataset(body.application.dataset)
            for split in ("dev", "test"):
                for a in ds[split]:
                    if a["id"] == body.application.id:
                        app_id = a["id"]
                        if [d["text"] for d in a["documents"]] == [d["text"] for d in docs]:
                            truth = a["label"]  # only credit ground truth if the documents were not edited
        except FileNotFoundError:
            pass
    rec = await service.start_run(body.system, body.goal, docs, application_id=app_id, ground_truth=truth)
    return {"id": rec["id"]}


@app.get("/api/runs")
def runs(limit: int = 50):
    live = {r["id"]: r for r in service.ACTIVE.values()}
    items = store.list_runs(limit)
    seen = {i["id"] for i in items}
    for r in live.values():
        if r["id"] not in seen:
            items.insert(0, {k: r.get(k) for k in ("id", "created", "system", "label", "status", "goal", "application_id", "ground_truth",
                                                   "correct", "decision", "metrics", "provider", "model", "simulated", "error")})
    return items


@app.get("/api/runs/{run_id}")
def run(run_id: str):
    rec = service.get_run(run_id)
    if not rec:
        raise HTTPException(404, "run not found")
    return rec


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, start: int = Query(0, alias="from")):
    if not service.get_run(run_id):
        raise HTTPException(404, "run not found")

    async def gen():
        idx = start
        while True:
            rec = service.get_run(run_id)
            if rec is None:
                break
            evs = rec.get("events", [])
            while idx < len(evs):
                yield f"data: {json.dumps(evs[idx], default=str)}\n\n"
                idx += 1
            if rec["status"] != "running" and idx >= len(rec.get("events", [])):
                yield f"data: {json.dumps({'type': 'stream_end', 'data': {'status': rec['status']}})}\n\n"
                break
            await asyncio.sleep(0.25)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ------------------------------------------------------------------ evaluations
class EvalIn(BaseModel):
    dataset: str = "synthetic"
    split: str = "test"
    systems: list[str] = Field(default_factory=lambda: ["agentforge", "hand_built", "single_llm"])
    repeats: int = Field(1, ge=1, le=5)
    n_apps: Optional[int] = Field(default=None, ge=2, le=100)
    orchestrator_eval: bool = True
    ablation: bool = True
    seed: int = 2026


_eval_tasks: set[asyncio.Task] = set()


@app.post("/api/evaluations")
async def create_eval(body: EvalIn):
    systems = [s for s in body.systems if s in SYSTEMS]
    if body.ablation and "agentforge_unconstrained" not in systems:
        systems.append("agentforge_unconstrained")
    if not systems:
        raise HTTPException(400, "pick at least one system")
    try:
        data.load_dataset(body.dataset)
    except FileNotFoundError:
        raise HTTPException(404, "dataset not found")
    rec = {
        "id": service.new_id("eval"), "created": time.time(), "status": "queued",
        "config": {**body.model_dump(), "systems": systems, "goal": DEFAULT_GOAL},
        "progress": {"done": 0, "total": 0}, "results": None, "orchestrator": None, "error": None,
        **service.provider_info(),
        "temperature": cfg.temperature,
    }
    store.save_eval(rec)
    task = asyncio.create_task(run_evaluation(rec, store.save_eval))
    _eval_tasks.add(task)
    task.add_done_callback(_eval_tasks.discard)
    return {"id": rec["id"]}


@app.get("/api/evaluations")
def evaluations():
    return store.list_evals()


@app.get("/api/evaluations/{eval_id}")
def evaluation(eval_id: str):
    rec = store.get_eval(eval_id)
    if not rec:
        raise HTTPException(404, "evaluation not found")
    return rec


# ------------------------------------------------------------------ overview
@app.get("/api/overview")
def overview():
    runs_ = store.list_runs(8)
    evals = store.list_evals(1)
    latest = store.get_eval(evals[0]["id"]) if evals else None
    return {**store.counts(), **service.provider_info(), "recent_runs": runs_, "latest_evaluation": latest}
