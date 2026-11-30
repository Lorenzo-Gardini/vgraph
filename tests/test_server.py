import shutil
import sys
import threading
import types
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vgraph.engine import Execution, Status
from vgraph.server.app import create_app
from vgraph.server.views import execution_view, safe_repr

ROOT = Path(__file__).resolve().parent.parent
RETRY = (ROOT / "examples/graphs/retry.yaml").read_text()


@pytest.fixture
def graphs(tmp_path):
    d = tmp_path / "graphs"
    d.mkdir()
    shutil.copy(ROOT / "examples/graphs/retry.yaml", d)
    return d


@pytest.fixture
def client(graphs):
    with TestClient(create_app(ROOT / "examples/flows", graphs)) as c:
        sys.modules["flows.retry"].DELAY = 0
        yield c


def wait_run(ws, run_id):
    while True:
        m = ws.receive_json()
        if m["type"] == "run" and m["run_id"] == run_id and m["status"] != "running":
            return m


def test_functions_and_graph_crud(client, graphs):
    fns = client.get("/api/functions").json()
    assert "flows.retry:download" in {f["ref"] for f in fns["functions"]}
    assert fns["errors"] == []
    assert client.get("/api/graphs").json() == {"graphs": ["retry"]}
    got = client.get("/api/graphs/retry").json()
    assert got["issues"] == [] and got["skeleton"] == ""
    assert client.get("/api/graphs/nope").status_code == 404
    assert client.put("/api/graphs/copy", json=got["graph"]).status_code == 200
    assert client.get("/api/graphs").json() == {"graphs": ["copy", "retry"]}
    assert client.delete("/api/graphs/copy").status_code == 204
    assert client.delete("/api/graphs/copy").status_code == 404
    assert client.post("/api/validate", json=got["graph"]).json()["issues"] == []


def test_put_invalid_graph_saves_and_reports(client, graphs):
    bad = {"vgraph": 1, "nodes": {"a": {"fn": "flows.retry:missing"}}}
    out = client.put("/api/graphs/bad", json=bad).json()
    assert out["issues"] and (graphs / "bad.yaml").exists()


@pytest.mark.parametrize("name", ["..%2Fsecrets", "a.b", "a%2Fb"])
def test_bad_names_rejected(client, name):
    assert client.get(f"/api/graphs/{name}").status_code == 400
    assert client.put(f"/api/graphs/{name}", json={"vgraph": 1, "nodes": {}}).status_code == 400
    assert client.delete(f"/api/graphs/{name}").status_code == 400


def test_run_validation_errors(client, graphs):
    shutil.copy(ROOT / "examples/graphs/ingest.yaml", graphs)
    r = client.post("/api/graphs/ingest/runs", json={"inputs": ""})
    assert r.status_code == 422 and r.json() == {"errors": ["path: required"]}
    client.put("/api/graphs/bad", json={"vgraph": 1, "nodes": {"a": {"fn": "x:y"}}})
    r = client.post("/api/graphs/bad/runs", json={"inputs": ""})
    assert r.status_code == 409 and r.json()["issues"]


def test_run_events_and_snapshot(client):
    with client.websocket_connect("/api/events") as ws:
        r = client.post("/api/graphs/retry/runs", json={"inputs": ""})
        assert r.status_code == 201
        run_id = r.json()["run_id"]
        seen = []
        while True:
            m = ws.receive_json()
            seen.append(m["type"])
            if m["type"] == "run" and m["status"] != "running":
                break
    assert m["status"] == "ok" and m["run_id"] == run_id and m["graph"] == "retry"
    assert "node" in seen and "pass" in seen
    snap = client.get(f"/api/runs/{run_id}").json()
    assert snap["status"] == "ok" and snap["graph"] == "retry"
    assert [e["status"] for e in snap["executions"]["publish"]] == ["ok"]
    assert len(snap["executions"]["download"]) == 3
    assert client.get("/api/graphs/retry/runs").json()["runs"][0]["run_id"] == run_id
    one = client.get(f"/api/runs/{run_id}/nodes/publish/1").json()
    assert one["outputs"]["publish"]["repr"] == "'published after 3 attempts'"
    assert client.get(f"/api/runs/{run_id}/nodes/publish/9").status_code == 404
    assert client.get("/api/runs/00000000-0000-0000-0000-000000000000").status_code == 404


def test_stop_run(client):
    sys.modules["flows.retry"].DELAY = 0.2
    with client.websocket_connect("/api/events") as ws:
        run_id = client.post("/api/graphs/retry/runs", json={"inputs": ""}).json()["run_id"]
        assert client.post(f"/api/runs/{run_id}/stop").status_code == 202
        assert wait_run(ws, run_id)["status"] == "stopped"
    assert client.get(f"/api/runs/{run_id}").json()["status"] == "stopped"


def test_reload_mid_run_keeps_old_code(tmp_path, graphs):
    gate = threading.Event()
    sys.modules["vgraph_test_gate"] = types.ModuleType("vgraph_test_gate")
    sys.modules["vgraph_test_gate"].gate = gate  # type: ignore[attr-defined]
    pkg = tmp_path / "hotpkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    src = (
        "import vgraph_test_gate\nfrom vgraph import node\n\n@node\n"
        "def f() -> str:\n    vgraph_test_gate.gate.wait(10)\n    return {!r}\n"
    )
    (pkg / "m.py").write_text(src.format("old"))
    (graphs / "hot.yaml").write_text("vgraph: 1\nnodes:\n  f: {fn: 'hotpkg.m:f'}\n")
    try:
        with TestClient(create_app(pkg, graphs)) as c, c.websocket_connect("/api/events") as ws:
            run_id = c.post("/api/graphs/hot/runs", json={"inputs": ""}).json()["run_id"]
            while ws.receive_json()["type"] != "node":
                pass
            (pkg / "m.py").write_text(src.format("newer"))
            c.app.state.vgraph.reload()  # type: ignore[attr-defined]
            gate.set()
            assert wait_run(ws, run_id)["status"] == "ok"
            out = c.get(f"/api/runs/{run_id}/nodes/f/1").json()["outputs"]["f"]["repr"]
            assert out == "'old'"
            run2 = c.post("/api/graphs/hot/runs", json={"inputs": ""}).json()["run_id"]
            assert wait_run(ws, run2)["status"] == "ok"
            assert c.get(f"/api/runs/{run2}/nodes/f/1").json()["outputs"]["f"]["repr"] == "'newer'"
    finally:
        for m in [m for m in sys.modules if m == "hotpkg" or m.startswith("hotpkg.")]:
            del sys.modules[m]
        del sys.modules["vgraph_test_gate"]


def test_reload_with_errors_keeps_functions(tmp_path, graphs):
    pkg = tmp_path / "brkpkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "m.py").write_text("from vgraph import node\n\n@node\ndef f() -> int:\n    return 1\n")
    try:
        with TestClient(create_app(pkg, graphs)) as c:
            (pkg / "m.py").write_text("raise RuntimeError('oops')\n")
            c.app.state.vgraph.reload()  # type: ignore[attr-defined]
            out = c.get("/api/functions").json()
            assert [f["ref"] for f in out["functions"]] == ["brkpkg.m:f"]
            assert "oops" in out["errors"][0]["message"]
    finally:
        for m in [m for m in sys.modules if m == "brkpkg" or m.startswith("brkpkg.")]:
            del sys.modules[m]


def test_static_mounted_only_when_built(client):
    assert client.get("/").status_code == 404  # no static/index.html in the package


class Unprintable(Exception):
    def __str__(self) -> str:
        raise RuntimeError("no")


class UnprintableRepr:
    def __repr__(self) -> str:
        raise RuntimeError("x" * 10_000)


def test_error_and_repr_hardening():
    ex = Execution("n", 1, Status.FAILED, error=Unprintable())
    assert execution_view(ex)["error"] == "Unprintable: <unprintable Unprintable>"
    ex = Execution("n", 1, Status.FAILED, error=ValueError("y" * 10_000))
    assert len(execution_view(ex)["error"]) == 4096
    assert len(execution_view(ex, full=True)["error"]) > 10_000
    assert len(safe_repr(UnprintableRepr())[0]) == 4096
