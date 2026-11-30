"""File watcher: .py changes reload the registry, graph .yaml changes are announced."""

from __future__ import annotations

import asyncio
import importlib.util
import logging
from collections.abc import Iterable
from pathlib import Path

from watchfiles import Change, awatch

from vgraph.server.state import AppState

log = logging.getLogger("vgraph")


def handle_changes(state: AppState, changes: Iterable[tuple[Change, str]]) -> None:
    """Handle one batch of changes. Must run on the event loop thread."""
    paths = [Path(p) for _, p in changes]
    if any(p.suffix == ".py" and "__pycache__" not in p.parts for p in paths):
        state.reload()
    graphs = state.graphs_dir.resolve()
    for name in dict.fromkeys(
        p.stem for p in paths if p.suffix == ".yaml" and p.resolve().parent == graphs
    ):
        state.publish({"type": "graph_changed", "name": name})


def watch_roots(state: AppState) -> list[Path]:
    target = Path(state.target)
    if target.is_dir():
        code = target
    else:
        spec = importlib.util.find_spec(str(state.target).split(".")[0])
        code = Path(spec.origin).parent if spec and spec.origin else None
    return [p for p in (code, state.graphs_dir) if p is not None and p.is_dir()]


async def watch(state: AppState, stop: asyncio.Event) -> None:
    roots = watch_roots(state)
    if not roots:
        return
    async for changes in awatch(*roots, stop_event=stop):
        try:
            handle_changes(state, changes)
        except Exception:
            log.exception("vgraph: failed to handle file changes")
