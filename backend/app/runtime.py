from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .tools import ToolContext

Emit = Callable[[str, dict], Awaitable[None]]


async def _noop(_t: str, _d: dict) -> None:
    return None


@dataclass
class Runtime:
    goal: str
    documents: list[dict[str, str]]
    emit: Emit = _noop
    constrained: bool = True
    ledger: dict[str, dict[str, Any]] = field(default_factory=dict)  # fact_id -> {value, agent, tool}
    ctx: ToolContext = field(init=False)

    def __post_init__(self) -> None:
        self.ctx = ToolContext(documents=self.documents, ledger=self.ledger)
