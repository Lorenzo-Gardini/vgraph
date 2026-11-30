import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

from vgraph.compile import Issue
from vgraph.engine import Execution, RunStatus, Status
from vgraph.registry import _spec, node, ref_of
from vgraph.server.state import RunHistory, RunRecord
from vgraph.server.views import execution_view, function_view, issue_view, safe_repr


class CsvError(Exception):
    pass


class Boom:
    def __repr__(self) -> str:
        raise ValueError("boom")


def test_safe_repr():
    text, truncated = safe_repr("x" * 5000)
    assert len(text) == 4096 and truncated
    assert safe_repr("x" * 5000, limit=None) == (repr("x" * 5000), False)
    assert safe_repr(Boom()) == ("<repr failed: ValueError: boom>", False)


def test_execution_view_failed():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    try:
        raise CsvError("bad row")
    except CsvError as e:
        ex = Execution(
            "n",
            1,
            Status.FAILED,
            inputs={"a": 1},
            outputs={"e": e},
            error=e,
            traceback="tb",
            started_at=now,
        )
    v = execution_view(ex)
    assert v["error"] == "CsvError: bad row" and v["traceback"] == "tb"
    assert v["status"] == "failed" and v["started_at"] == now.isoformat()
    assert v["ended_at"] is None and v["inputs"] == {"a": {"repr": "1", "truncated": False}}
    assert "CsvError" in v["outputs"]["e"]["repr"]
    json.dumps(v)
    ex.inputs["a"] = "y" * 5000
    assert execution_view(ex)["inputs"]["a"]["truncated"]
    assert not execution_view(ex, full=True)["inputs"]["a"]["truncated"]


def test_function_view_and_issue_view():
    @node
    def f(rows: list[int] | CsvError, n: int = 3) -> int:
        return n

    spec = _spec(f)
    v = function_view(spec)
    assert v["ref"] == ref_of(f) and v["kind"] == "node" and v["name"] == "f"
    assert v["params"][0] == {
        "name": "rows",
        "type": "list[int] | CsvError",
        "required": True,
        "default": None,
        "accepts": ["CsvError"],
    }
    assert v["params"][1]["default"] == "3" and not v["params"][1]["required"]
    json.dumps(v)
    assert issue_view(Issue("c", "m", "n", ("a", "b"))) == {
        "code": "c",
        "message": "m",
        "node": "n",
        "edge": ["a", "b"],
    }
    assert issue_view(Issue("c", "m"))["edge"] is None


def _rec(graph: str) -> RunRecord:
    return RunRecord(uuid4(), graph, RunStatus.RUNNING, datetime.now(UTC), {}, asyncio.Event())


def test_history_keeps_newest():
    h = RunHistory()
    recs = [_rec("g") for _ in range(25)]
    for r in recs:
        h.add("g", r)
    assert h.list("g") == recs[:-21:-1]
    assert h.get(recs[0].run_id) is None and h.get(recs[-1].run_id) is recs[-1]
    assert h.list("other") == []
