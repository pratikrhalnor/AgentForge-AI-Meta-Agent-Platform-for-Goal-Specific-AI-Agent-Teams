"""Agent factory: builds a runnable agent from one entry of a validated spec.

An agent = (role prompt + task) + (tools run deterministically) + (one LLM call that interprets the tool
facts and cites them). Facts are written to the shared evidence ledger so the report can link claims back."""
from __future__ import annotations

import json
import re
import time
from typing import Any

from .catalogue import AGENT_RULES, DECISION_POLICY, ROLES
from .jsonutil import parse_json
from .llm import LLMError, llm
from .runtime import Runtime
from .tools import TOOL_REGISTRY

AGENT_SCHEMA = """{
  "summary": "<=60 words, plain language",
  "verdict": "<short label, e.g. PASS / REVIEW / FAIL / LOW / MEDIUM / HIGH / COMPLETE>",
  "findings": [{"statement": "one factual sentence", "fact_ids": ["tool.fact"], "severity": "info|warning|risk"}]
}"""

REPORT_SCHEMA = """{
  "recommendation": "APPROVE | DECLINE",
  "risk_level": "LOW | MEDIUM | HIGH",
  "confidence": 0.0-1.0,
  "needs_human_review": true|false,
  "executive_summary": "<=80 words for a human underwriter",
  "claims": [{"text": "one factual sentence", "fact_ids": ["tool.fact", "..."]}],
  "key_risks": ["short phrase"],
  "mitigants": ["short phrase"]
}"""


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def resolve_tools(requested: list[str], constrained: bool) -> list[str]:
    out: list[str] = []
    for t in requested or []:
        if t in TOOL_REGISTRY:
            out.append(t)
        elif not constrained:
            # unconstrained arm: best-effort binding by normalised-name containment
            n = _norm(t)
            for name in TOOL_REGISTRY:
                if _norm(name) in n or (len(n) > 3 and n in _norm(name)):
                    out.append(name)
                    break
    return list(dict.fromkeys(out))


def _fmt_value(v: Any) -> str:
    if isinstance(v, (list, dict)):
        return json.dumps(v)
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def make_agent(spec_agent: dict[str, Any], is_report: bool, rt: Runtime):
    aid = spec_agent["id"]
    role_name = spec_agent.get("role")
    role = ROLES.get(role_name)

    async def run(upstream: dict[str, dict]) -> dict[str, Any]:
        t0 = time.perf_counter()
        await rt.emit("agent_started", {"agent": aid, "role": role_name, "tools": spec_agent.get("tools", [])})
        tools = resolve_tools(spec_agent.get("tools", []), rt.constrained)
        own_facts: dict[str, Any] = {}
        for tname in tools:
            try:
                facts = TOOL_REGISTRY[tname].fn(rt.ctx)
            except Exception as e:  # noqa: BLE001
                await rt.emit("tool_error", {"agent": aid, "tool": tname, "error": str(e)})
                continue
            for k, v in facts.items():
                fid = f"{tname}.{k}"
                rt.ledger[fid] = {"value": v, "agent": aid, "tool": tname}
                own_facts[fid] = v
            await rt.emit("tool_called", {"agent": aid, "tool": tname, "facts": {k: v for k, v in list(facts.items())[:8]}})

        base = role.base_prompt if role else f"You are the {role_name or aid} agent in a financial risk team."
        system = "\n\n".join(
            x for x in [
                base,
                spec_agent.get("prompt") or "",
                AGENT_RULES,
                DECISION_POLICY if is_report else "",
                "OUTPUT JSON SCHEMA:\n" + (REPORT_SCHEMA if is_report else AGENT_SCHEMA),
            ] if x
        )
        up_lines = []
        for did, out in upstream.items():
            up_lines.append(f"[{did} / {out.get('role')}] verdict={out.get('verdict')}; {out.get('summary')}")
            for f in out.get("findings", [])[:6]:
                up_lines.append(f"   - {f.get('statement')} (cites: {', '.join(f.get('fact_ids', []))})")
        if is_report:
            visible = rt.ledger  # the report agent may cite any evidence produced upstream
        else:
            visible = {k: rt.ledger[k] for k in own_facts}
            for did in upstream:
                for k, v in rt.ledger.items():
                    if v["agent"] == did:
                        visible[k] = v
        fact_lines = [f"{fid} = {_fmt_value(v['value'])}" for fid, v in visible.items()]
        user = (
            f"GOAL: {rt.goal}\nYOUR TASK: {spec_agent.get('task', '')}\n\n"
            f"UPSTREAM AGENT OUTPUTS:\n{chr(10).join(up_lines) or '(none)'}\n\n"
            f"FACTS (id = value):\n{chr(10).join(fact_lines) or '(no tool facts available)'}"
        )
        payload = {"role": role_name, "agent": aid, "is_report": is_report, "facts": {k: v["value"] for k, v in visible.items()},
                   "upstream": upstream}

        out: dict[str, Any] = {
            "agent_id": aid, "role": role_name, "status": "ok", "is_report": is_report, "tools": tools,
            "facts": own_facts, "summary": "", "verdict": "", "findings": [], "error": None,
        }
        try:
            data = None
            for attempt in (1, 2):
                resp = await llm.complete(system, user, tag="report" if is_report else "agent", payload=payload,
                                          max_tokens=1600 if is_report else 900)
                try:
                    data = parse_json(resp.text)
                    break
                except Exception:  # noqa: BLE001
                    user += "\n\nYour previous reply was not valid JSON. Reply with ONE valid JSON object only."
            if data is None:
                raise ValueError("model did not return valid JSON")
            if is_report:
                out["report"] = data
                out["summary"] = str(data.get("executive_summary", ""))
                out["verdict"] = str(data.get("recommendation", ""))
            else:
                out["summary"] = str(data.get("summary", ""))
                out["verdict"] = str(data.get("verdict", ""))
                fl = []
                for f in (data.get("findings") or [])[:8]:
                    if not isinstance(f, dict):
                        continue
                    ids = [i for i in (f.get("fact_ids") or []) if isinstance(i, str)]
                    fl.append({"statement": str(f.get("statement", "")), "fact_ids": ids,
                               "severity": f.get("severity", "info"),
                               "verified": bool(ids) and all(i in rt.ledger for i in ids)})
                out["findings"] = fl
        except (LLMError, ValueError) as e:
            out["status"] = "failed"
            out["error"] = str(e)
        out["seconds"] = round(time.perf_counter() - t0, 3)
        await rt.emit("agent_finished", {k: out[k] for k in ("agent_id", "role", "status", "verdict", "summary", "seconds", "error", "findings", "tools")})
        return out

    return run
