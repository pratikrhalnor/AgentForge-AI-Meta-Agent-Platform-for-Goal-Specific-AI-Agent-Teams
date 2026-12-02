"""Run manager: starts runs as background tasks, records live events, persists results."""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Optional

from . import store
from .config import cfg
from .runner import SYSTEM_LABELS, execute_system

ACTIVE: dict[str, dict[str, Any]] = {}
_tasks: set[asyncio.Task] = set()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def provider_info() -> dict[str, Any]:
    p = cfg.resolved_provider()
    return {"provider": p, "model": cfg.model_for(p), "simulated": p == "mock"}


async def start_run(system: str, goal: str, documents: list[dict[str, str]], *, application_id: Optional[str] = None,
                    ground_truth: Optional[int] = None) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "id": new_id("run"), "created": time.time(), "system": system, "label": SYSTEM_LABELS[system], "status": "running",
        "goal": goal, "application_id": application_id, "ground_truth": ground_truth, "documents": documents,
        "events": [], "result": None, "error": None, **provider_info(),
    }
    ACTIVE[rec["id"]] = rec
    store.save_run(rec)

    async def emit(t: str, d: dict) -> None:
        rec["events"].append({"seq": len(rec["events"]), "ts": time.time(), "type": t, "data": d})

    async def work() -> None:
        try:
            res = await execute_system(system, goal, documents, emit=emit)
            rec["result"] = res
            rec["status"] = res["status"]
            rec["error"] = res["error"]
            rec["decision"] = res.get("decision")
            rec["metrics"] = res["metrics"]
            if ground_truth is not None and res.get("decision"):
                rec["correct"] = (1 if res["decision"]["predicted_default"] else 0) == ground_truth
        except Exception as e:  # noqa: BLE001
            rec["status"], rec["error"] = "failed", f"{type(e).__name__}: {e}"
            await emit("run_finished", {"status": "failed", "error": rec["error"]})
        finally:
            store.save_run(rec)
            await asyncio.sleep(30)
            ACTIVE.pop(rec["id"], None)

    task = asyncio.create_task(work())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return rec


def get_run(run_id: str) -> Optional[dict[str, Any]]:
    return ACTIVE.get(run_id) or store.get_run(run_id)
