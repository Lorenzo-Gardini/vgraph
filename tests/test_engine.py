import asyncio
import time
from dataclasses import dataclass
from enum import Enum

import pytest

from vgraph.engine import NodeEvent, PassEvent, RunEvent, RunStatus, Status, execute
from vgraph.registry import branch, node


class CsvError(Exception): ...


class Fmt(Enum):
    CSV = "csv"
    JSON = "json"


class Verdict(Enum):
    RETRY = "retry"
    OK = "ok"


@dataclass
class Parsed:
    table: list[int]
    n_rows: int


@branch
def by_format(path: str) -> Fmt:
    return Fmt(path.rsplit(".", 1)[1])  # unknown suffix -> ValueError


@node
def parse_csv(path: str) -> Parsed:
    if "bad" in path:
        raise CsvError("bad csv")
    return Parsed([1, 2], 2)


@node(out="table")
def parse_json(path: str) -> list[int]:
    return [3]


@node
def merge(table: list[int] | CsvError) -> str:
    return f"error: {table}" if isinstance(table, CsvError) else f"rows: {table}"


@node
def json_only(table: list[int]) -> int:
    return len(table)


@node
def after() -> int:
    return 1


@node
def needs_rows(table: list[int] | CsvError, n_rows: int) -> int:
    return n_rows


@node
def handle(by_format: Fmt | ValueError) -> str:
    return type(by_format).__name__


def by_reason(result, name):
    return [(e.status, e.skip_reason) for e in result.executions[name]]


async def run(compile_yaml, text, *fns, **inputs):
    cg, issues = compile_yaml(text, *fns)
    assert cg is not None, issues
    return await execute(cg, inputs)


# --- linear, branches, joins --------------------------------------------------------------


@node
def read(path: str) -> str:
    return path.upper()


@node
def count(read: str) -> int:
    return len(read)


@node(out="merge")
def combine(read: str, count: int) -> str:
    return f"{read}:{count}"


LINEAR = """
vgraph: 1
nodes:
  read: {fn: read, next: [count]}
  count: {fn: count, next: [merge]}
  merge: {fn: combine}
"""


async def test_linear(compile_yaml):
    cg, _ = compile_yaml(LINEAR, read, count, combine)
    assert cg is not None
    events = []
    result = await execute(
        cg,
        {"path": "a.csv"},
        on_event=lambda e: events.append(
            (e.execution.node, e.execution.status) if isinstance(e, NodeEvent) else e
        ),
    )
    assert result.status == RunStatus.OK == "ok"
    assert result.run_id.version == 4
    assert result.outputs == {"merge": {"merge": "A.CSV:5"}}
    assert result.executions["count"][0].inputs == {"read": "A.CSV"}
    assert result.executions["merge"][0].inputs == {"read": "A.CSV", "count": 5}
    assert all(ex[0].status == Status.OK for ex in result.executions.values())
    assert events[0] == RunEvent(result.run_id, RunStatus.RUNNING)
    assert events[1:3] == [("read", Status.RUNNING), ("read", Status.OK)]
    assert events[-1] == RunEvent(result.run_id, RunStatus.OK)


BRANCH = """
vgraph: 1
nodes:
  by_format: {fn: by_format, next: {CSV: parse_csv, JSON: parse_json}}
  parse_csv: {fn: parse_csv, next: [merge]}
  parse_json: {fn: parse_json, next: [merge, json_only]}
  merge: {fn: merge}
  json_only: {fn: json_only}
"""
BRANCH_FNS = (by_format, parse_csv, parse_json, merge, json_only)


async def test_branch_csv_path(compile_yaml):
    result = await run(compile_yaml, BRANCH, *BRANCH_FNS, path="a.csv")
    assert result.status == "ok"
    assert result.executions["by_format"][0].branch_exit == "CSV"
    assert by_reason(result, "parse_json") == [(Status.SKIPPED, "branch not taken (by_format=CSV)")]
    assert by_reason(result, "json_only") == [(Status.SKIPPED, "all predecessors skipped")]
    assert result.outputs == {"merge": {"merge": "rows: [1, 2]"}}


async def test_branch_json_path(compile_yaml):
    result = await run(compile_yaml, BRANCH, *BRANCH_FNS, path="a.json")
    assert result.status == "ok"
    assert result.outputs == {"merge": {"merge": "rows: [3]"}, "json_only": {"json_only": 1}}


@node
def src(path: str) -> str:
    return path


@node
def slow_a(src: str) -> int:
    time.sleep(0.2)
    return 1


@node
def slow_b(src: str) -> int:
    time.sleep(0.2)
    return 2


@node
async def anode(slow_a: int = 0, slow_b: int = 0) -> int:  # defaults: compile flags a parallel join
    await asyncio.sleep(0.01)
    return slow_a + slow_b


async def test_fan_out_parallel_and_async(compile_yaml):
    text = """
vgraph: 1
nodes:
  src: {fn: src, next: [slow_a, slow_b]}
  slow_a: {fn: slow_a, next: [anode]}
  slow_b: {fn: slow_b, next: [anode]}
  anode: {fn: anode}
"""
    t0 = time.perf_counter()
    result = await run(compile_yaml, text, src, slow_a, slow_b, anode, path="p")
    assert time.perf_counter() - t0 < 0.35
    assert result.outputs == {"anode": {"anode": 3}}


# --- exceptions as values ------------------------------------------------------------------


async def test_handler_receives_exception(compile_yaml):
    result = await run(compile_yaml, BRANCH, *BRANCH_FNS, path="bad.csv")
    failed = result.executions["parse_csv"][0]
    assert failed.status == Status.FAILED
    assert isinstance(failed.error, CsvError)
    assert failed.outputs == {"table": failed.error, "n_rows": failed.error}
    assert failed.traceback and "CsvError: bad csv" in failed.traceback
    assert result.executions["merge"][0].inputs["table"] is failed.error
    assert result.outputs == {"merge": {"merge": "error: bad csv"}}
    assert result.status == "ok"


@pytest.mark.parametrize(
    ("text", "fns", "name", "reason"),
    [
        (
            "parse_csv: {fn: parse_csv, next: [after]}\n  after: {fn: after}",
            (parse_csv, after),
            "after",
            "upstream failed: parse_csv",
        ),
        (
            "parse_csv: {fn: parse_csv, next: [needs_rows]}\n  needs_rows: {fn: needs_rows}",
            (parse_csv, needs_rows),
            "needs_rows",
            "upstream failed: parse_csv",
        ),
        (
            "parse_csv: {fn: parse_csv, next: [after]}\n  after: {fn: after, next: [merge]}\n"
            "  merge: {fn: merge}",
            (parse_csv, after, merge),
            "merge",
            "all predecessors skipped",
        ),
        ("parse_csv: {fn: parse_csv}", (parse_csv,), "parse_csv", None),
    ],
    ids=["ordering-only", "needs-n_rows", "distant-handler", "failing-terminal"],
)
async def test_unhandled_failure(compile_yaml, text, fns, name, reason):
    result = await run(compile_yaml, f"vgraph: 1\nnodes:\n  {text}\n", *fns, path="bad.csv")
    assert result.status == RunStatus.FAILED
    expected = Status.FAILED if reason is None else Status.SKIPPED
    assert by_reason(result, name) == [(expected, reason)]


async def test_failing_branch_handled_by_exit(compile_yaml):
    text = """
vgraph: 1
nodes:
  by_format: {fn: by_format, next: {CSV: handle, JSON: parse_json}}
  handle: {fn: handle}
  parse_json: {fn: parse_json}
"""
    result = await run(compile_yaml, text, by_format, handle, parse_json, path="a.txt")
    assert result.executions["by_format"][0].status == Status.FAILED
    assert result.outputs == {"handle": {"handle": "ValueError"}}
    assert by_reason(result, "parse_json") == [(Status.SKIPPED, "upstream failed: by_format")]
    assert result.status == "ok"


async def test_no_fail_fast(compile_yaml):
    text = "vgraph: 1\nnodes:\n  parse_csv: {fn: parse_csv}\n  slow_a: {fn: slow_a}\n"
    cg, _ = compile_yaml(text, parse_csv, slow_a)
    assert cg is not None
    result = await execute(cg, {"path": "bad.csv", "src": "x"})
    assert result.executions["parse_csv"][0].status == Status.FAILED
    assert result.outputs == {"slow_a": {"slow_a": 1}}
    assert result.status == "failed"


@node
def boom() -> int:
    raise SystemExit(3)


async def test_system_exit_propagates(compile_yaml):
    cg, _ = compile_yaml("vgraph: 1\nnodes:\n  boom: {fn: boom}\n", boom)
    assert cg is not None
    with pytest.raises(SystemExit):
        await execute(cg, {})


async def test_branch_returning_wrong_type(compile_yaml):
    @branch
    def by_format() -> Fmt:
        return "csv"  # type: ignore[return-value]

    text = "vgraph: 1\nnodes:\n  by_format: {fn: by_format, next: {CSV: after, JSON: after}}\n"
    text += "  after: {fn: after}\n"
    result = await run(compile_yaml, text, by_format, after)
    ex = result.executions["by_format"][0]
    assert ex.status == Status.FAILED
    assert isinstance(ex.error, TypeError)
    assert str(ex.error) == "by_format returned 'csv', expected Fmt"
    assert result.status == "failed"


# --- loops ---------------------------------------------------------------------------------


async def test_retry_loop(compile_yaml):
    calls = []

    @node
    def download(url: str) -> str:
        calls.append(url)
        return f"data{len(calls)}"

    @branch
    def check(download: str) -> Verdict:
        return Verdict.RETRY if len(calls) < 3 else Verdict.OK

    @node
    def done(download: str) -> str:
        return download

    text = """
vgraph: 1
nodes:
  download: {fn: download, next: [check]}
  check: {fn: check, next: {RETRY: download, OK: done}}
  done: {fn: done}
"""
    cg, issues = compile_yaml(text, download, check, done)
    assert cg is not None, issues
    events = []
    result = await execute(cg, {"url": "u"}, on_event=events.append)
    assert [e.number for e in result.executions["download"]] == [1, 2, 3]
    passes = [e for e in events if isinstance(e, PassEvent)]
    assert passes == [PassEvent(result.run_id, "download", ("download", "check", "done"))] * 2
    assert [e.status for e in result.executions["done"]] == [Status.OK]
    assert result.outputs == {"done": {"done": "data3"}}
    assert result.status == "ok"


async def test_feedback_loop(compile_yaml):
    rounds = []

    @node(out="draft")
    def generate(feedback: str = "") -> str:
        return feedback + "!"

    @node(out="feedback")
    def validate(draft: str) -> str:
        rounds.append(draft)
        return f"fix {len(rounds)}"

    class Again(Enum):
        AGAIN = 1
        DONE = 2

    @branch
    def decide(feedback: str) -> Again:
        return Again.AGAIN if feedback == "fix 1" else Again.DONE

    @node
    def finish(draft: str) -> str:
        return draft

    text = """
vgraph: 1
nodes:
  generate: {fn: generate, next: [validate]}
  validate: {fn: validate, next: [decide]}
  decide: {fn: decide, next: {AGAIN: generate, DONE: finish}}
  finish: {fn: finish}
"""
    result = await run(compile_yaml, text, generate, validate, decide, finish)
    assert [e.inputs for e in result.executions["generate"]] == [
        {"feedback": ""},
        {"feedback": "fix 1"},
    ]
    assert result.outputs == {"finish": {"finish": "fix 1!"}}


# --- stop ----------------------------------------------------------------------------------


async def test_stop(compile_yaml):
    text = "vgraph: 1\nnodes:\n  src: {fn: src, next: [slow_a]}\n"
    text += "  slow_a: {fn: slow_a, next: [after]}\n"
    text += "  after: {fn: after}\n"
    cg, _ = compile_yaml(text, src, slow_a, after)
    assert cg is not None
    stop = asyncio.Event()
    task = asyncio.create_task(execute(cg, {"path": "p"}, stop=stop))
    await asyncio.sleep(0.05)
    stop.set()
    result = await task
    assert by_reason(result, "slow_a") == [(Status.OK, None)]
    assert by_reason(result, "after") == [(Status.SKIPPED, "stopped by user")]
    assert result.status == RunStatus.STOPPED
