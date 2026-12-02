"""Meta-orchestrator: turns a financial goal into a JSON agent specification.

constrained=True  -> roles/tools come from the catalogue and registry; a validator checks the spec and the
                     LLM gets up to MAX_REVISIONS chances to repair it.
constrained=False -> ablation arm: no catalogue, no registry, no validator (free-form generation).
"""
from __future__ import annotations

import json
from typing import Any, Awaitable, Callable, Optional

from .catalogue import AGENT_RULES, MAX_AGENTS, MAX_REVISIONS, MIN_AGENTS, ROLES
from .jsonutil import parse_json
from .llm import llm
from .spec import normalise_spec, structural_errors, validate_spec
from .tools import TOOL_REGISTRY

Emit = Callable[[str, dict], Awaitable[None]]

SPEC_SHAPE = """{
  "goal": "<restate the goal>",
  "agents": [
    {"id": "<snake_case id>", "role": "<role name>", "task": "<one sentence: what this agent must do for THIS goal>",
     "prompt": "<extra instructions for the agent, may be empty>", "tools": ["<tool name>"], "depends_on": ["<agent id>"]}
  ]
}"""


def _catalogue_text() -> str:
    lines = ["ROLE CATALOGUE (choose only from these roles):"]
    for r in ROLES.values():
        lines.append(f"- {r.name}: {r.description} Allowed tools: {', '.join(r.allowed_tools)}.")
    lines.append("\nTOOL REGISTRY:")
    for t in TOOL_REGISTRY.values():
        lines.append(f"- {t.name}: {t.description}")
    return "\n".join(lines)


CONSTRAINED_SYSTEM = f"""You are the meta-orchestrator of a financial multi-agent system. Given a financial goal you design the
smallest sufficient team of AI agents and output a JSON agent specification.

{_catalogue_text()}

HARD CONSTRAINTS (a validator will reject violations):
1. Between {MIN_AGENTS} and {MAX_AGENTS} agents; at most one agent per role.
2. Every agent's role must be a role name from the catalogue; every tool must be a registry tool allowed for that role.
3. depends_on must reference other agent ids and the graph must be acyclic. Agents that need another agent's output depend on it.
4. Exactly one report_generation agent. It depends on every other agent (directly or through another agent) and nobody depends on it.
5. Pick only the roles the goal actually needs. Document extraction usually comes first when documents must be read.

Output exactly one JSON object with this shape:
{SPEC_SHAPE}"""

UNCONSTRAINED_SYSTEM = f"""You are the meta-orchestrator of a financial multi-agent system. Given a financial goal, design a team of AI
agents that will accomplish it and output a JSON agent specification. Choose any roles, tool names and
dependencies you think are best.

Output exactly one JSON object with this shape:
{SPEC_SHAPE}"""


async def generate_spec(
    goal: str,
    *,
    constrained: bool = True,
    emit: Optional[Emit] = None,
) -> dict[str, Any]:
    """Returns {"spec": dict|None, "attempts": [...], "valid": bool, "constrained": bool}."""

    async def _emit(t: str, d: dict) -> None:
        if emit:
            await emit(t, d)

    attempts: list[dict[str, Any]] = []
    if not constrained:
        await _emit("orchestrator_started", {"constrained": False, "goal": goal})
        resp = await llm.complete(
            UNCONSTRAINED_SYSTEM, f"GOAL: {goal}", tag="orchestrator_unconstrained", payload={"goal": goal}
        )
        try:
            spec = normalise_spec(parse_json(resp.text))
            errs = structural_errors(spec)
        except Exception as e:  # noqa: BLE001
            spec, errs = None, [f"unparseable reply: {e}"]
        full_errs = validate_spec(spec) if spec else errs
        attempts.append({"attempt": 1, "spec": spec, "errors": errs, "would_fail_constrained_validation": full_errs})
        await _emit("spec_attempt", attempts[-1])
        return {"spec": spec, "attempts": attempts, "valid": not errs,
                "constrained_valid": not full_errs, "constrained": False}

    await _emit("orchestrator_started", {"constrained": True, "goal": goal})
    user = f"GOAL: {goal}"
    spec: dict | None = None
    for attempt in range(1, MAX_REVISIONS + 2):
        resp = await llm.complete(
            CONSTRAINED_SYSTEM, user, tag="orchestrator",
            payload={"goal": goal, "attempt": attempt, "previous_errors": attempts[-1]["errors"] if attempts else []},
        )
        try:
            raw = parse_json(resp.text)
            spec = normalise_spec(raw)
            spec["goal"] = spec.get("goal") or goal
            errs = validate_spec(spec)
        except Exception as e:  # noqa: BLE001
            spec, errs = None, [f"reply was not a valid JSON spec: {e}"]
        attempts.append({"attempt": attempt, "spec": spec, "errors": errs})
        await _emit("spec_attempt", attempts[-1])
        if not errs:
            await _emit("spec_validated", {"attempt": attempt, "agents": len(spec["agents"])})
            return {"spec": spec, "attempts": attempts, "valid": True, "constrained_valid": True, "constrained": True}
        user = (
            f"GOAL: {goal}\n\nYour previous specification was rejected by the validator:\n"
            + "\n".join(f"- {e}" for e in errs)
            + "\n\nPrevious specification:\n" + json.dumps(spec, indent=1)
            + "\n\nReturn a corrected JSON specification that fixes every error."
        )
    return {"spec": spec, "attempts": attempts, "valid": False, "constrained_valid": False, "constrained": True}
