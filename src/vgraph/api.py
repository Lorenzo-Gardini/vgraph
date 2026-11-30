"""Public Python API: ``load(path, functions).run(**inputs)`` (spec §4.6)."""

import asyncio
from pathlib import Path
from typing import Any

from vgraph.compile import CompiledGraph, Issue, compile_graph
from vgraph.engine import RunResult, execute
from vgraph.inputs import coerce_inputs
from vgraph.model import parse_graph_yaml
from vgraph.registry import Param, discover


class GraphValidationError(ValueError):
    def __init__(self, issues: list[Issue], context: list[str] | None = None):
        super().__init__("\n".join([f"{i.code}: {i.message}" for i in issues] + (context or [])))
        self.issues = issues


class Graph:
    def __init__(self, compiled: CompiledGraph):
        self._compiled = compiled

    @property
    def inputs(self) -> dict[str, Param]:
        return self._compiled.inputs

    def run(self, **inputs: Any) -> RunResult:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.arun(**inputs))
        raise RuntimeError("use 'await graph.arun(...)' inside an event loop")

    async def arun(self, **inputs: Any) -> RunResult:
        return await execute(self._compiled, coerce_inputs(self._compiled, inputs))


def load(path: str | Path, functions: str | Path) -> Graph:
    """Load and validate a graph file against the functions found in ``functions``."""
    registry = discover(functions)
    compiled, issues = compile_graph(parse_graph_yaml(Path(path).read_text()), registry)
    if issues or compiled is None:
        raise GraphValidationError(issues, [f"{i.module}: {i.message}" for i in registry.issues])
    return Graph(compiled)
