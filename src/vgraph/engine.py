"""Asyncio execution engine: join rule, exceptions as values, loops, stop and events."""

from __future__ import annotations

import asyncio
import traceback
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from vgraph.compile import Binding, CompiledGraph
from vgraph.registry import FunctionSpec
from vgraph.typing_utils import extract_outputs


class Status(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"


class RunStatus(StrEnum):
    RUNNING = "running"
    OK = "ok"
    FAILED = "failed"
    STOPPED = "stopped"


@dataclass
class Execution:
    node: str
    number: int
    status: Status
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    error: Exception | None = None
    traceback: str | None = None
    skip_reason: str | None = None
    branch_exit: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None


@dataclass(frozen=True)
class NodeEvent:
    run_id: UUID
    execution: Execution


@dataclass(frozen=True)
class PassEvent:
    run_id: UUID
    target: str
    reset: tuple[str, ...]


@dataclass(frozen=True)
class RunEvent:
    run_id: UUID
    status: RunStatus


Event = NodeEvent | PassEvent | RunEvent


@dataclass
class RunResult:
    run_id: UUID
    status: RunStatus
    outputs: dict[str, dict[str, Any]]  # terminal node id -> outputs of its latest OK execution
    executions: dict[str, list[Execution]]


_MISSING = object()


def _now() -> datetime:
    return datetime.now(UTC)


async def _invoke(spec: FunctionSpec, kwargs: dict[str, Any]) -> tuple[Any, BaseException | None]:
    try:
        if spec.is_async:
            return await spec.fn(**kwargs), None
        return await asyncio.to_thread(spec.fn, **kwargs), None
    except asyncio.CancelledError:
        raise
    except BaseException as e:  # noqa: BLE001 - returned so the scheduler can re-raise non-Exceptions
        return None, e


class _Run:
    def __init__(
        self,
        cg: CompiledGraph,
        inputs: Mapping[str, Any],
        run_id: UUID,
        on_event: Callable[[Event], None] | None,
        stop: asyncio.Event | None,
    ) -> None:
        self.cg, self.topo, self.inputs, self.run_id = cg, cg.topology, inputs, run_id
        self.on_event, self.stop = on_event, stop or asyncio.Event()
        self.executions: dict[str, list[Execution]] = {n: [] for n in self.topo.nodes}
        self.current: dict[str, Execution | None] = dict.fromkeys(self.topo.nodes)  # None: pending
        self.finished: dict[str, tuple[int, Execution]] = {}  # latest OK/FAILED, with finish order
        self.handled: set[int] = set()  # id() of FAILED executions read by a direct successor
        self.tasks: dict[asyncio.Task[tuple[Any, BaseException | None]], Execution] = {}
        self.passes: list[
            tuple[str, tuple[str, ...]]
        ] = []  # back edges waiting for in-flight nodes
        self.seq = 0
        self.foreign_failure = False  # a node skipped for a failure it could not legally handle

    def emit(self, event: Event) -> None:
        if self.on_event is not None:
            self.on_event(event)

    def record(self, node: str, status: Status, **kw: Any) -> Execution:
        ex = Execution(node, len(self.executions[node]) + 1, status, **kw)
        self.executions[node].append(ex)
        self.current[node] = ex
        self.emit(NodeEvent(self.run_id, ex))
        return ex

    # --- inputs ---------------------------------------------------------------------------

    def resolve(self, b: Binding) -> tuple[Any, Execution | None]:
        """Value for a binding and the execution it comes from (None: graph input / default).

        The value is ``_MISSING`` when nothing produced it and there is no default.
        """
        found = [self.finished[p] for p in b.producers + b.feedback if p in self.finished]
        if found:
            ex = max(found, key=lambda f: f[0])[1]
            return (ex.error if ex.status == Status.FAILED else ex.outputs[b.param]), ex
        if b.graph_input and b.param in self.inputs:
            return self.inputs[b.param], None
        return (b.default if b.has_default else _MISSING), None

    # --- join rule, R1-R3 -------------------------------------------------------------------

    def pred_state(self, p: str, n: str) -> tuple[Status, str | None] | None:
        """State of forward predecessor ``p`` as seen by ``n``; None while unfinished."""
        ex = self.current[p]
        if ex is None or ex.status == Status.RUNNING:
            return None
        if ex.status == Status.OK and ex.branch_exit is not None:
            exits = {e.exit for e in self.topo.preds(n) if e.src == p}
            if ex.branch_exit not in exits:
                return Status.SKIPPED, f"branch not taken ({p}={ex.branch_exit})"
        return ex.status, None

    def decide(self, n: str) -> bool:
        """Start or skip a pending node whose predecessors are all finished."""
        preds = list(dict.fromkeys(e.src for e in self.topo.preds(n)))
        states = {p: self.pred_state(p, n) for p in preds}
        if any(s is None for s in states.values()):
            return False
        if preds and all(s[0] == Status.SKIPPED for s in states.values() if s):
            reasons = [s[1] for s in states.values() if s]
            reason = reasons[0] if all(reasons) else "all predecessors skipped"
            self.record(n, Status.SKIPPED, skip_reason=reason, ended_at=_now())
            return True
        spec = self.cg.specs[n]
        accepts = {p.name: p.accepts for p in spec.params}
        resolved = {x: self.resolve(b) for x, b in self.cg.bindings[n].items()}
        sources = [src for _, src in resolved.values()]
        # R2: a failed direct predecessor must be read; R3: only its current failure, if accepted.
        unread = [
            p
            for p, s in states.items()
            if s and s[0] == Status.FAILED and not any(src is self.current[p] for src in sources)
        ]
        rejected = [
            src
            for x, (v, src) in resolved.items()
            if src is not None and src.status == Status.FAILED and not isinstance(v, accepts[x])
        ]
        foreign = [  # a failure from a non-predecessor or an earlier pass: never handleable here
            src
            for src in sources
            if src is not None
            and src.status == Status.FAILED
            and not (src.node in preds and src is self.current[src.node])
        ]
        self.foreign_failure |= bool(foreign)
        if unhandled := unread + [src.node for src in foreign + rejected]:
            reason = f"upstream failed: {unhandled[0]}"
            self.record(n, Status.SKIPPED, skip_reason=reason, ended_at=_now())
            return True
        if missing := [x for x, (v, _) in resolved.items() if v is _MISSING]:
            reason = f"missing input: {missing[0]}"
            self.record(n, Status.SKIPPED, skip_reason=reason, ended_at=_now())
            return True
        self.handled.update(id(src) for src in sources if src and src.status == Status.FAILED)
        ex = self.record(
            n, Status.RUNNING, inputs={x: v for x, (v, _) in resolved.items()}, started_at=_now()
        )
        self.tasks[asyncio.create_task(_invoke(spec, ex.inputs))] = ex
        return True

    # --- completion, back edges ---------------------------------------------------------

    def complete(self, ex: Execution, value: Any, error: BaseException | None) -> None:
        spec = self.cg.specs[ex.node]
        if error is not None and not isinstance(error, Exception):
            raise error
        ex.ended_at = _now()
        if error is None:
            try:
                if spec.enum is not None and not isinstance(value, spec.enum):
                    raise TypeError(f"{ex.node} returned {value!r}, expected {spec.enum.__name__}")
                ex.outputs = extract_outputs(spec.return_hint, spec.outputs, value)
                ex.status = Status.OK
                ex.branch_exit = value.name if spec.enum is not None else None
            except Exception as e:  # noqa: BLE001 - a bad return value fails this node only
                error = e
        if error is not None:
            ex.status = Status.FAILED
            ex.error = error
            ex.traceback = "".join(traceback.format_exception(error))
            ex.outputs = dict.fromkeys(spec.outputs, error)
        self.seq += 1
        self.finished[ex.node] = (self.seq, ex)
        self.emit(NodeEvent(self.run_id, ex))
        back = [e.dst for e in self.topo.back if e.src == ex.node and e.exit == ex.branch_exit]
        if ex.status == Status.OK and back and not self.stop.is_set():
            target = back[0]
            loop = self.topo.reachable(target) | {target}
            reset = tuple(m for m in self.topo.nodes if m in loop)
            self.passes.append((target, reset))

    def blocked(self) -> set[str]:
        return {m for _, reset in self.passes for m in reset}

    def start_passes(self) -> bool:
        running = {ex.node for ex in self.tasks.values()}
        if not self.passes or running & set(self.passes[0][1]):
            return False
        target, reset = self.passes.pop(0)
        for m in reset:
            self.current[m] = None
        self.emit(PassEvent(self.run_id, target, reset))
        return True

    # --- scheduler ----------------------------------------------------------------------

    async def run(self) -> RunResult:
        self.emit(RunEvent(self.run_id, RunStatus.RUNNING))
        # shortcut: no iteration limit, add max_iterations in YAML if runaway loops become a problem
        stopper = asyncio.create_task(self.stop.wait())
        try:
            while True:
                progress = True
                while progress and not self.stop.is_set():
                    progress = self.start_passes()
                    blocked = self.blocked()
                    for n in self.topo.nodes:
                        if self.stop.is_set():  # may be set by an on_event callback mid-sweep
                            break
                        if self.current[n] is None and n not in blocked and self.decide(n):
                            progress = True
                if not self.tasks:
                    break
                waits = [*self.tasks] if stopper.done() else [*self.tasks, stopper]
                done, _ = await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    if task is not stopper:
                        self.complete(self.tasks.pop(task), *task.result())  # type: ignore[misc]
        finally:
            stopper.cancel()
        reason = "stopped by user" if self.stop.is_set() else "all predecessors skipped"
        for n in self.topo.nodes:
            if self.current[n] is None:
                self.record(n, Status.SKIPPED, skip_reason=reason, ended_at=_now())
        return self.result()

    def result(self) -> RunResult:
        if self.stop.is_set():
            status = RunStatus.STOPPED
        elif self.foreign_failure or any(
            ex.status == Status.FAILED and id(ex) not in self.handled
            for exs in self.executions.values()
            for ex in exs
        ):
            status = RunStatus.FAILED
        else:
            status = RunStatus.OK
        sources = {e.src for e in self.topo.forward + self.topo.back}
        outputs = {}
        for n in self.topo.nodes:
            ok = [ex for ex in self.executions[n] if ex.status == Status.OK]
            if n not in sources and ok:
                outputs[n] = ok[-1].outputs
        self.emit(RunEvent(self.run_id, status))
        return RunResult(self.run_id, status, outputs, self.executions)


async def execute(
    cg: CompiledGraph,
    inputs: Mapping[str, Any],
    *,
    run_id: UUID | None = None,
    on_event: Callable[[Event], None] | None = None,
    stop: asyncio.Event | None = None,
) -> RunResult:
    """Run a compiled graph with already-validated inputs (spec §4.3-4.6)."""
    return await _Run(cg, inputs, run_id or uuid.uuid4(), on_event, stop).run()
