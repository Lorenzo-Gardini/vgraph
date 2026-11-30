"""In-memory run history."""

from __future__ import annotations

import asyncio
import importlib
import importlib.util
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from vgraph.engine import Execution, RunStatus
from vgraph.registry import ImportIssue, discover, is_user_code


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


class AppState:
    """Everything the HTTP app shares: registry, run history, subscribers and running tasks."""

    def __init__(self, target: str | Path, graphs_dir: Path):
        self.target = target
        self.graphs_dir = graphs_dir
        self.history = RunHistory()
        self.subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self.running: dict[asyncio.Task[Any], asyncio.Event] = {}  # task -> its stop event
        self.registry = discover(target)
        self.registry_errors: list[ImportIssue] = self.registry.issues

    def publish(self, message: dict[str, Any]) -> None:
        for q in self.subscribers:
            q.put_nowait(message)

    def _target_modules(self) -> set[str]:
        path = Path(self.target)
        if path.is_dir():  # every module living under the directory, helpers included
            root = path.resolve()
            return {
                m
                for m, mod in sys.modules.items()
                if (f := getattr(mod, "__file__", None))
                and (p := Path(f).resolve()).is_relative_to(root)
                and is_user_code(p.relative_to(root))
            }
        mods = {str(self.target), *(s.fn.__module__ for s in self.registry.functions.values())}
        return {m for m in sys.modules if any(m == r or m.startswith(r + ".") for r in mods)}

    def reload(self) -> None:
        """Re-import the target; on import errors keep the old functions and expose the errors.

        Must be called on the event loop thread (it publishes to subscriber queues).
        """
        for name in self._target_modules():
            f = getattr(sys.modules[name], "__file__", None)
            if f and f.endswith(".py"):  # a same-size, same-second edit would reuse a stale .pyc
                Path(importlib.util.cache_from_source(f)).unlink(missing_ok=True)
            del sys.modules[name]
        importlib.invalidate_caches()
        new = discover(self.target)
        if new.issues:
            self.registry_errors = new.issues
        else:
            self.registry, self.registry_errors = new, []
        self.publish({"type": "registry_changed"})
