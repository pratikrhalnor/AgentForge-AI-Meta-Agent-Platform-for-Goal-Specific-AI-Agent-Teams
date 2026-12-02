"""Builds a LangGraph StateGraph from a team spec: one node per agent, edges from dependencies.
Fan-in uses a list edge so an agent waits for ALL of its dependencies."""
from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from .factory import make_agent
from .runtime import Runtime


def _merge(a: dict, b: dict) -> dict:
    return {**(a or {}), **(b or {})}


class WFState(TypedDict):
    outputs: Annotated[dict, _merge]


def sinks_of(spec: dict) -> list[str]:
    used = {d for a in spec["agents"] for d in (a.get("depends_on") or [])}
    return [a["id"] for a in spec["agents"] if a["id"] not in used]


def report_agent_id(spec: dict, constrained: bool) -> str | None:
    for a in spec["agents"]:
        if a.get("role") == "report_generation":
            return a["id"]
    if not constrained:
        s = sinks_of(spec)
        return s[-1] if s else None
    return None


def build_workflow(spec: dict, rt: Runtime):
    g = StateGraph(WFState)
    rid = report_agent_id(spec, rt.constrained)
    for a in spec["agents"]:
        run = make_agent(a, a["id"] == rid, rt)
        deps = list(a.get("depends_on") or [])

        def make_node(agent_id: str, dep_ids: list[str], runner):
            async def node(state: WFState) -> dict[str, Any]:
                up = {d: state["outputs"][d] for d in dep_ids if d in state.get("outputs", {})}
                out = await runner(up)
                return {"outputs": {agent_id: out}}

            return node

        g.add_node(a["id"], make_node(a["id"], deps, run))
    for a in spec["agents"]:
        deps = list(a.get("depends_on") or [])
        if not deps:
            g.add_edge(START, a["id"])
        elif len(deps) == 1:
            g.add_edge(deps[0], a["id"])
        else:
            g.add_edge(deps, a["id"])
    for s in sinks_of(spec):
        g.add_edge(s, END)
    return g.compile()
