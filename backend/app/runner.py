"""Executes one assessment with one of four systems and returns a normalised, auditable result."""
from __future__ import annotations

import time
from typing import Any, Awaitable, Callable, Optional

from .baselines import HAND_BUILT_SPEC, SINGLE_SYSTEM, single_llm_ledger, single_llm_user
from .documents import parse_documents
from .jsonutil import parse_json
from .llm import LLMError, UsageMeter, current_meter, llm
from .orchestrator import generate_spec
from .runtime import Runtime
from .spec import normalise_spec, structural_errors, validate_spec
from .tools import run_all_reference_tools
from .traceability import audit_report
from .workflow import build_workflow, report_agent_id

SYSTEMS = ["agentforge", "hand_built", "single_llm", "agentforge_unconstrained"]
SYSTEM_LABELS = {
    "agentforge": "AgentForge (constrained)",
    "hand_built": "Hand-built team",
    "single_llm": "Single LLM",
    "agentforge_unconstrained": "AgentForge (unconstrained)",
}
Emit = Callable[[str, dict], Awaitable[None]]


def _normalise_report(rep: Any) -> tuple[Optional[dict], Optional[str]]:
    if not isinstance(rep, dict):
        return None, "report agent returned no report"
    rec = str(rep.get("recommendation", "")).strip().upper()
    if rec not in ("APPROVE", "DECLINE"):
        return None, f"invalid recommendation {rep.get('recommendation')!r}"
    claims = []
    for c in rep.get("claims") or []:
        if isinstance(c, dict):
            claims.append({"text": str(c.get("text", "")),
                           "fact_ids": [x for x in (c.get("fact_ids") or []) if isinstance(x, str)]})
        elif isinstance(c, str):
            claims.append({"text": c, "fact_ids": []})
    try:
        conf = float(rep.get("confidence", 0.5))
    except (TypeError, ValueError):
        conf = 0.5
    out = {
        "recommendation": rec,
        "risk_level": str(rep.get("risk_level", "")).upper() or None,
        "confidence": max(0.0, min(1.0, conf)),
        "needs_human_review": bool(rep.get("needs_human_review", False)),
        "executive_summary": str(rep.get("executive_summary", "")),
        "claims": claims,
        "key_risks": [str(x) for x in (rep.get("key_risks") or [])],
        "mitigants": [str(x) for x in (rep.get("mitigants") or [])],
    }
    if "estimated_default_probability" in rep:
        out["estimated_default_probability"] = rep["estimated_default_probability"]
    return out, None


async def execute_system(
    system: str,
    goal: str,
    documents: list[dict[str, str]],
    *,
    emit: Optional[Emit] = None,
) -> dict[str, Any]:
    if system not in SYSTEMS:
        raise ValueError(f"unknown system {system}")

    async def _emit(t: str, d: dict) -> None:
        if emit:
            await emit(t, d)

    meter = UsageMeter()
    token = current_meter.set(meter)
    t0 = time.perf_counter()
    result: dict[str, Any] = {
        "system": system, "label": SYSTEM_LABELS[system], "status": "completed", "error": None,
        "spec": None, "attempts": [], "agent_outputs": [], "report": None, "audit": None,
        "orchestrator": None, "decision": None,
    }
    try:
        await _emit("run_started", {"system": system, "goal": goal})
        reference = run_all_reference_tools(documents)

        if system == "single_llm":
            await _emit("agent_started", {"agent": "single_llm", "role": "single_prompt", "tools": []})
            fields, _ = parse_documents(documents)
            resp = await llm.complete(SINGLE_SYSTEM, single_llm_user(goal, documents), tag="single_llm",
                                      payload={"fields": fields}, max_tokens=1500)
            try:
                data = parse_json(resp.text)
            except ValueError:
                resp = await llm.complete(SINGLE_SYSTEM, single_llm_user(goal, documents) + "\n\nReply with ONE valid JSON object only.",
                                          tag="single_llm", payload={"fields": fields}, max_tokens=1500)
                data = parse_json(resp.text)
            report, err = _normalise_report(data)
            ledger = single_llm_ledger(documents)
            result["agent_outputs"] = [{"agent_id": "single_llm", "role": "single_prompt", "status": "ok" if report else "failed",
                                        "verdict": (report or {}).get("recommendation", ""), "summary": (report or {}).get("executive_summary", ""),
                                        "findings": [], "tools": [], "facts": {}, "error": err}]
            await _emit("agent_finished", {**result["agent_outputs"][0], "seconds": round(time.perf_counter() - t0, 3)})
            if err:
                result.update(status="failed", error=err)
            else:
                result["audit"] = audit_report(report, ledger, reference)
                result["report"] = report
        else:
            constrained = system != "agentforge_unconstrained"
            if system == "hand_built":
                spec = normalise_spec(HAND_BUILT_SPEC)
                result["orchestrator"] = {"skipped": True}
                await _emit("spec_validated", {"attempt": 0, "agents": len(spec["agents"]), "source": "hand_built"})
                spec_errors = validate_spec(spec)
            else:
                gen = await generate_spec(goal, constrained=constrained, emit=_emit)
                spec = gen["spec"]
                result["attempts"] = gen["attempts"]
                result["orchestrator"] = {"valid": gen["valid"], "constrained_valid": gen.get("constrained_valid"),
                                          "attempts": len(gen["attempts"])}
                spec_errors = [] if gen["valid"] else (gen["attempts"][-1]["errors"] if gen["attempts"] else ["no spec"])
                if not constrained:
                    spec_errors = structural_errors(spec) if spec else spec_errors
            result["spec"] = spec
            if spec:
                await _emit("spec_ready", {"spec": spec, "valid": not spec_errors})
            if spec_errors or not spec:
                result.update(status="failed", error="Team specification rejected: " + "; ".join(spec_errors[:3]))
            else:
                rt = Runtime(goal=goal, documents=documents, emit=_emit, constrained=constrained)
                graph = build_workflow(spec, rt)
                final = await graph.ainvoke({"outputs": {}})
                outs = final["outputs"]
                order = [a["id"] for a in spec["agents"]]
                result["agent_outputs"] = [outs[i] for i in order if i in outs]
                rid = report_agent_id(spec, constrained)
                rout = outs.get(rid) if rid else None
                report, err = _normalise_report((rout or {}).get("report"))
                if err or not report:
                    result.update(status="failed", error=err or (rout or {}).get("error") or "no report produced")
                else:
                    result["audit"] = audit_report(report, rt.ledger, reference)
                    result["report"] = report
                result["ledger"] = {k: v for k, v in rt.ledger.items()}
    except LLMError as e:
        result.update(status="failed", error=str(e))
    except Exception as e:  # noqa: BLE001
        result.update(status="failed", error=f"{type(e).__name__}: {e}")
    finally:
        current_meter.reset(token)

    secs = time.perf_counter() - t0
    rep = result["report"]
    if rep:
        result["decision"] = {"recommendation": rep["recommendation"], "predicted_default": rep["recommendation"] == "DECLINE"}
    result["metrics"] = {"seconds": round(secs, 3), "agents": len(result["agent_outputs"]), **meter.snapshot()}
    await _emit("run_finished", {"status": result["status"], "error": result["error"]})
    return result
