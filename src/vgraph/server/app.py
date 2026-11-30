"""FastAPI app: REST for graphs and runs, one WebSocket for live events."""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from vgraph.compile import CompiledGraph, compile_graph
from vgraph.engine import Event, NodeEvent, PassEvent, RunEvent, RunStatus, execute
from vgraph.inputs import InputError, input_skeleton, parse_inputs
from vgraph.model import GraphFile, dump_graph_yaml, parse_graph_yaml
from vgraph.server.state import AppState, RunRecord
from vgraph.server.views import execution_view, function_view, issue_view
from vgraph.server.watch import watch

_NAME = re.compile(r"^[A-Za-z0-9_-]+$")
_SHUTDOWN_GRACE = 5.0
_LOCAL_HOSTS = ["127.0.0.1", "localhost"]


class RunRequest(BaseModel):
    inputs: str = ""


def _check(g: GraphFile, state: AppState) -> tuple[CompiledGraph | None, dict[str, Any]]:
    cg, issues = compile_graph(g, state.registry)
    return cg, {
        "issues": [issue_view(i) for i in issues],
        "skeleton": input_skeleton(cg) if cg else "",
    }


def _foreign_origin(origin: str | None) -> bool:
    """A page from another site (any port of a local host is ours: the Vite dev server)."""
    return origin is not None and urlsplit(origin).hostname not in _LOCAL_HOSTS


def _record_view(r: RunRecord) -> dict[str, Any]:
    return {
        "run_id": str(r.run_id),
        "status": r.status.value,
        "started_at": r.started_at.isoformat(),
    }


def create_app(target: str | Path, graphs_dir: Path) -> FastAPI:
    state = AppState(target, graphs_dir)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        stop_watch = asyncio.Event()
        watcher = asyncio.create_task(watch(state, stop_watch))
        yield
        stop_watch.set()
        with suppress(Exception):  # a dead watcher must not skip run cleanup
            await watcher
        for stop in state.running.values():
            stop.set()
        if state.running:
            _done, pending = await asyncio.wait(list(state.running), timeout=_SHUTDOWN_GRACE)
            for t in pending:
                t.cancel()

    app = FastAPI(title="vgraph", lifespan=lifespan)
    app.state.vgraph = state
    # DNS rebinding: a foreign page reaching us by IP still sends its own Host
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_LOCAL_HOSTS)

    @app.middleware("http")
    async def same_origin_writes(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.method not in ("GET", "HEAD") and _foreign_origin(request.headers.get("origin")):
            return PlainTextResponse("cross-origin request refused", status_code=403)
        return await call_next(request)

    def graph_path(name: str) -> Path:
        if not _NAME.fullmatch(name):
            raise HTTPException(400, f"invalid graph name: {name!r}")
        return state.graphs_dir / f"{name}.yaml"

    def load(name: str) -> GraphFile:
        path = graph_path(name)
        if not path.is_file():
            raise HTTPException(404, f"no such graph: {name}")
        try:
            return parse_graph_yaml(path.read_text())
        except Exception as e:  # noqa: BLE001 - unreadable file is reported, not a crash
            raise HTTPException(422, f"invalid graph file: {e}") from e

    def get_run(run_id: UUID) -> RunRecord:
        if (r := state.history.get(run_id)) is None:
            raise HTTPException(404, "no such run")
        return r

    @app.get("/api/functions")
    def functions() -> dict[str, Any]:
        return {
            "functions": [function_view(s) for s in state.registry.functions.values()],
            "errors": [{"module": e.module, "message": e.message} for e in state.registry_errors],
        }

    @app.get("/api/graphs")
    def list_graphs() -> dict[str, Any]:
        return {"graphs": sorted(p.stem for p in state.graphs_dir.glob("*.yaml"))}

    @app.get("/api/graphs/{name:path}/runs")
    def list_runs(name: str) -> dict[str, Any]:
        graph_path(name)
        return {"runs": [_record_view(r) for r in state.history.list(name)]}

    @app.post("/api/graphs/{name:path}/runs", status_code=201)
    async def start_run(name: str, body: RunRequest) -> Response:
        cg, view = _check(load(name), state)
        if cg is None or view["issues"]:
            return JSONResponse({"issues": view["issues"]}, status_code=409)
        try:
            inputs = parse_inputs(cg, body.inputs)
        except InputError as e:
            return JSONResponse({"errors": e.errors}, status_code=422)
        record = RunRecord(uuid4(), name, RunStatus.RUNNING, datetime.now(UTC), {}, asyncio.Event())
        state.history.add(name, record)

        def on_event(ev: Event) -> None:
            base = {"run_id": str(record.run_id), "graph": name}
            match ev:
                case NodeEvent(execution=ex):
                    seen = record.executions.setdefault(ex.node, [])
                    if not any(x is ex for x in seen):
                        seen.append(ex)
                    state.publish({"type": "node", **base, "execution": execution_view(ex)})
                case PassEvent():
                    msg = {"type": "pass", **base, "target": ev.target, "reset": list(ev.reset)}
                    state.publish(msg)
                case RunEvent():
                    record.status = ev.status
                    state.publish({"type": "run", **base, "status": ev.status.value})

        task = asyncio.create_task(
            execute(cg, inputs, run_id=record.run_id, on_event=on_event, stop=record.stop)
        )
        state.running[task] = record.stop

        def done(t: asyncio.Task[Any]) -> None:
            state.running.pop(t, None)
            if (
                not t.cancelled() and t.exception() is not None
            ):  # engine crashed: never leave RUNNING
                record.status = RunStatus.FAILED
                state.publish(
                    {"type": "run", "run_id": str(record.run_id), "graph": name, "status": "failed"}
                )

        task.add_done_callback(done)
        return JSONResponse({"run_id": str(record.run_id)}, status_code=201)

    @app.get("/api/graphs/{name:path}")
    def get_graph(name: str) -> dict[str, Any]:
        g = load(name)
        return {"graph": g.model_dump(), **_check(g, state)[1]}

    @app.put("/api/graphs/{name:path}")
    def put_graph(name: str, graph: GraphFile) -> dict[str, Any]:
        path = graph_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.tmp")  # same dir so os.replace is atomic
        tmp.write_text(dump_graph_yaml(graph))
        os.replace(tmp, path)
        state.publish({"type": "graph_changed", "name": name})
        return _check(graph, state)[1]

    @app.delete("/api/graphs/{name:path}", status_code=204)
    def delete_graph(name: str) -> Response:
        path = graph_path(name)
        if not path.is_file():
            raise HTTPException(404, f"no such graph: {name}")
        path.unlink()
        state.publish({"type": "graph_changed", "name": name})
        return Response(status_code=204)

    @app.post("/api/validate")
    def validate(graph: GraphFile) -> dict[str, Any]:
        return _check(graph, state)[1]

    @app.post("/api/runs/{run_id}/stop", status_code=202)
    def stop_run(run_id: UUID) -> Response:
        get_run(run_id).stop.set()
        return Response(status_code=202)

    @app.get("/api/runs/{run_id}/nodes/{node}/{number}")
    def run_execution(run_id: UUID, node: str, number: int) -> dict[str, Any]:
        for ex in get_run(run_id).executions.get(node, []):
            if ex.number == number:
                return execution_view(ex, full=True)
        raise HTTPException(404, "no such execution")

    @app.get("/api/runs/{run_id}")
    def run_snapshot(run_id: UUID) -> dict[str, Any]:
        r = get_run(run_id)
        return {
            **_record_view(r),
            "graph": r.graph,
            "executions": {n: [execution_view(e) for e in es] for n, es in r.executions.items()},
        }

    @app.websocket("/api/events")
    async def events(ws: WebSocket) -> None:
        if _foreign_origin(ws.headers.get("origin")):
            await ws.close(code=1008)  # policy violation; a missing Origin is a non-browser client
            return
        await ws.accept()
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        state.subscribers.add(q)

        async def pump() -> None:
            while True:
                await ws.send_json(await q.get())

        pump_task = asyncio.create_task(pump())
        try:
            while True:
                await ws.receive_text()  # only to notice the client leaving
        except WebSocketDisconnect:
            pass
        finally:
            pump_task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await pump_task
            state.subscribers.discard(q)

    static = Path(__file__).resolve().parent.parent / "static"
    if (static / "index.html").exists():
        app.mount("/", StaticFiles(directory=static, html=True), name="static")
    return app
