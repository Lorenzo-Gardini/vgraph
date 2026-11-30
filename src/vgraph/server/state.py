"""In-memory run history."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from vgraph.engine import Execution, RunStatus


@dataclass
class RunRecord:
    run_id: UUID
    graph: str
    status: RunStatus
    started_at: datetime
    executions: dict[str, list[Execution]]
    stop: asyncio.Event


class RunHistory:
    def __init__(self, max_per_graph: int = 20):
        self._max = max_per_graph
        self._by_graph: dict[str, deque[RunRecord]] = defaultdict(deque)
        self._by_id: dict[UUID, RunRecord] = {}

    def add(self, graph: str, run: RunRecord) -> None:
        runs = self._by_graph[graph]
        runs.append(run)
        self._by_id[run.run_id] = run
        while len(runs) > self._max:
            del self._by_id[runs.popleft().run_id]

    def list(self, graph: str) -> list[RunRecord]:
        return list(reversed(self._by_graph.get(graph, ())))

    def get(self, run_id: UUID) -> RunRecord | None:
        return self._by_id.get(run_id)
