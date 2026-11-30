import asyncio
from pathlib import Path

import pytest

from vgraph import GraphValidationError, InputError, RunStatus, load

ROOT = Path(__file__).parent.parent / "examples"
FLOWS = ROOT / "flows"


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    # the example modules are imported lazily by load(); patch after import
    def patch():
        import flows.ingest
        import flows.retry

        monkeypatch.setattr(flows.ingest, "DELAY", 0)
        monkeypatch.setattr(flows.retry, "DELAY", 0)

    return patch


def _load(name, fast):
    g = load(ROOT / "graphs" / f"{name}.yaml", FLOWS)
    fast()
    return g


@pytest.mark.parametrize("data", ["sales.csv", "sales.json"])
def test_ingest_ok(fast, data):
    result = _load("ingest", fast).run(path=str(ROOT / "data" / data))
    assert result.status == RunStatus.OK
    assert result.outputs["merge"]["merge"].n_rows == 2 + (data == "sales.csv")


def test_ingest_handles_csv_error(fast):
    result = _load("ingest", fast).run(path=str(ROOT / "data" / "broken.csv"))
    assert result.status == RunStatus.OK
    assert "skipped" in result.outputs["merge"]["merge"].summary


def test_retry_succeeds_on_third_attempt(fast):
    result = _load("retry", fast).run()
    assert result.status == RunStatus.OK
    assert [e.outputs["download"] for e in result.executions["download"]] == [1, 2, 3]
    assert result.outputs["publish"]["publish"] == "published after 3 attempts"


def test_unknown_function_raises(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("vgraph: 1\nnodes:\n  a: {fn: 'flows.ingest:nope'}\n")
    with pytest.raises(GraphValidationError) as e:
        load(bad, FLOWS)
    assert e.value.issues[0].code == "unknown_function"
    assert "unknown_function" in str(e.value)


def test_bad_input_raises(fast):
    g = _load("ingest", fast)
    with pytest.raises(InputError):
        g.run()
    assert set(g.inputs) == {"path"}


async def test_run_inside_loop_raises(fast):
    g = _load("ingest", fast)
    with pytest.raises(RuntimeError, match=r"use 'await graph.arun\(...\)' inside an event loop"):
        g.run(path="x")
    result = await g.arun(path=str(ROOT / "data" / "sales.csv"))
    assert result.status == RunStatus.OK
    assert asyncio.get_running_loop()
