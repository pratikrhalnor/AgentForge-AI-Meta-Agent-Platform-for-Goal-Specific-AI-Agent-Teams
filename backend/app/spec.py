"""Agent-team specification and its validator (3-7 agents, acyclic dependencies, mandatory report agent,
roles from the catalogue, tools from the registry and allowed for the role)."""
from __future__ import annotations

import re
from typing import Any

from .catalogue import MAX_AGENTS, MIN_AGENTS, ROLES
from .tools import TOOL_REGISTRY

ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
RESERVED_IDS = {"outputs", "start", "end", "__start__", "__end__"}


def find_cycle(deps: dict[str, list[str]]) -> list[str] | None:
    WHITE, GREY, BLACK = 0, 1, 2
    colour = {n: WHITE for n in deps}
    stack: list[str] = []

    def visit(n: str) -> list[str] | None:
        colour[n] = GREY
        stack.append(n)
        for d in deps.get(n, []):
            if d not in colour:
                continue
            if colour[d] == GREY:
                return stack[stack.index(d):] + [d]
            if colour[d] == WHITE:
                c = visit(d)
                if c:
                    return c
        stack.pop()
        colour[n] = BLACK
        return None

    for n in list(deps):
        if colour[n] == WHITE:
            c = visit(n)
            if c:
                return c
    return None


def structural_errors(spec: Any) -> list[str]:
    """Checks that do not depend on the catalogue (needed to run any graph at all)."""
    errs: list[str] = []
    if not isinstance(spec, dict) or not isinstance(spec.get("agents"), list) or not spec["agents"]:
        return ["spec must be a JSON object with a non-empty 'agents' list"]
    ids: list[str] = []
    for i, a in enumerate(spec["agents"]):
        if not isinstance(a, dict):
            errs.append(f"agent #{i + 1} is not an object")
            continue
        aid = a.get("id")
        if not isinstance(aid, str) or not ID_RE.match(aid) or aid in RESERVED_IDS:
            errs.append(f"agent #{i + 1} has an invalid id {aid!r} (use lowercase letters, digits, underscores)")
            continue
        if aid in ids:
            errs.append(f"duplicate agent id '{aid}'")
        ids.append(aid)
    deps = {}
    for a in spec["agents"]:
        if not isinstance(a, dict) or a.get("id") not in ids:
            continue
        d = a.get("depends_on") or []
        if not isinstance(d, list):
            errs.append(f"agent '{a['id']}': depends_on must be a list")
            d = []
        for x in d:
            if x == a["id"]:
                errs.append(f"agent '{a['id']}' depends on itself")
            elif x not in ids:
                errs.append(f"agent '{a['id']}' depends on unknown agent '{x}'")
        deps[a["id"]] = [x for x in d if x in ids and x != a["id"]]
    cyc = find_cycle(deps) if deps else None
    if cyc:
        errs.append("dependency cycle: " + " -> ".join(cyc))
    return errs


def validate_spec(spec: Any) -> list[str]:
    """Full constrained validation. Returns a list of human-readable errors (empty = valid)."""
    errs = structural_errors(spec)
    if not isinstance(spec, dict) or not isinstance(spec.get("agents"), list):
        return errs
    agents = [a for a in spec["agents"] if isinstance(a, dict)]
    n = len(agents)
    if n < MIN_AGENTS or n > MAX_AGENTS:
        errs.append(f"team has {n} agents; it must have between {MIN_AGENTS} and {MAX_AGENTS}")
    roles_seen: list[str] = []
    for a in agents:
        aid = a.get("id", "?")
        role = a.get("role")
        if role not in ROLES:
            errs.append(f"agent '{aid}': role {role!r} is not in the finance role catalogue")
            continue
        if role in roles_seen:
            errs.append(f"agent '{aid}': role '{role}' is used more than once")
        roles_seen.append(role)
        tools = a.get("tools")
        if not isinstance(tools, list) or not tools:
            errs.append(f"agent '{aid}': must list at least one tool")
            continue
        for t in tools:
            if t not in TOOL_REGISTRY:
                errs.append(f"agent '{aid}': tool {t!r} is not in the tool registry")
            elif t not in ROLES[role].allowed_tools:
                errs.append(f"agent '{aid}': tool '{t}' is not allowed for role '{role}'")
        if not isinstance(a.get("task"), str) or len(a.get("task", "").strip()) < 5:
            errs.append(f"agent '{aid}': needs a non-empty 'task'")
    reports = [a for a in agents if a.get("role") == "report_generation"]
    if len(reports) != 1:
        errs.append("exactly one report_generation agent is required")
    elif not structural_errors(spec):
        # the report agent must be the single sink and must (transitively) consume every other agent
        rid = reports[0]["id"]
        deps = {a["id"]: list(a.get("depends_on") or []) for a in agents}
        reach: set[str] = set()
        todo = [rid]
        while todo:
            x = todo.pop()
            for d in deps.get(x, []):
                if d not in reach:
                    reach.add(d)
                    todo.append(d)
        missing = [i for i in deps if i != rid and i not in reach]
        if missing:
            errs.append("report agent must depend (directly or indirectly) on every other agent; missing: " + ", ".join(missing))
        if any(rid in deps[i] for i in deps if i != rid):
            errs.append("no agent may depend on the report agent (it must be the last step)")
    return errs


def normalise_spec(spec: dict) -> dict:
    """Fill defaults so downstream code can rely on keys existing."""
    out = {"goal": spec.get("goal", ""), "agents": []}
    for a in spec.get("agents", []):
        if not isinstance(a, dict):
            continue
        out["agents"].append({
            "id": a.get("id"),
            "role": a.get("role"),
            "task": a.get("task", ""),
            "prompt": a.get("prompt", ""),
            "tools": list(a.get("tools") or []),
            "depends_on": list(a.get("depends_on") or []),
        })
    return out


def layers(spec: dict) -> list[list[str]]:
    """Topological layers (used for sanity checks and by the UI graph)."""
    deps = {a["id"]: list(a.get("depends_on") or []) for a in spec["agents"]}
    depth: dict[str, int] = {}

    def d(n: str, seen=()) -> int:
        if n in depth:
            return depth[n]
        if n in seen:
            return 0
        v = 0 if not deps.get(n) else 1 + max(d(x, seen + (n,)) for x in deps[n] if x in deps)
        depth[n] = v
        return v

    for n in deps:
        d(n)
    out: dict[int, list[str]] = {}
    for n, v in depth.items():
        out.setdefault(v, []).append(n)
    return [out[k] for k in sorted(out)]
