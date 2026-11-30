import os
import shutil
import sys
import threading
import types
from concurrent.futures import ThreadPoolExecutor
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
        mod = sys.modules["flows.retry"]
        old, mod.DELAY = mod.DELAY, 0
        yield c
        mod.DELAY = old


_pool = ThreadPoolExecutor(max_workers=4)


def recv(ws, timeout=10):
    """receive_json bounded by a timeout so a regression fails instead of hanging."""
    return _pool.submit(ws.receive_json).result(timeout)


def wait_run(ws, run_id):
    while True:
        m = recv(ws)
        if m["type"] == "run" and m["run_id"] == run_id and m["status"] != "running":
            return m


def wait_node(ws):
    while recv(ws)["type"] != "node":
        pass


@pytest.fixture
def gate():
    g = threading.Event()
    mod = types.ModuleType("vgraph_test_gate")
    mod.gate = g  # type: ignore[attr-defined]
    sys.modules["vgraph_test_gate"] = mod
    yield g
    g.set()
    del sys.modules["vgraph_test_gate"]


@pytest.fixture
def make_pkg(tmp_path):
    """Write a package/dir of modules and forget its modules and sys.path entry afterwards."""
    made = []

    def make(name, files, package=True):
        d = tmp_path / name
        d.mkdir()
        if package:
            (d / "__init__.py").write_text("")
        for fname, text in files.items():
            (d / fname).write_text(text)
        made.append(d)
        return d

    yield make
    for d in made:
        for m, mod in list(sys.modules.items()):
            f = getattr(mod, "__file__", None)
            if f and Path(f).resolve().is_relative_to(d.resolve()):
                del sys.modules[m]
        for entry in (str(d), str(d.parent)):
            if entry in sys.path:
                sys.path.remove(entry)


def reload(c):
    c.portal.call(c.app.state.vgraph.reload)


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
            m = recv(ws)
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


GATED = (
    "import vgraph_test_gate\nfrom vgraph import node\n\n"
    "@node\ndef a() -> int:\n    vgraph_test_gate.gate.wait(10)\n    return 1\n\n"
    "@node\ndef b() -> str:\n    return {!r}\n"
)
GATED_YAML = "vgraph: 1\nnodes:\n  a: {fn: 'gp.m:a', next: [b]}\n  b: {fn: 'gp.m:b'}\n"


def test_stop_run(graphs, make_pkg, gate):
    pkg = make_pkg("gp", {"m.py": GATED.format("x")})
    (graphs / "g.yaml").write_text(GATED_YAML)
    with TestClient(create_app(pkg, graphs)) as c, c.websocket_connect("/api/events") as ws:
        run_id = c.post("/api/graphs/g/runs", json={"inputs": ""}).json()["run_id"]
        wait_node(ws)  # a is running, blocked on the gate
        assert c.post(f"/api/runs/{run_id}/stop").status_code == 202
        gate.set()
        assert wait_run(ws, run_id)["status"] == "stopped"
        assert c.get(f"/api/runs/{run_id}").json()["status"] == "stopped"


def test_reload_mid_run_keeps_old_code(graphs, make_pkg, gate):
    pkg = make_pkg("gp", {"m.py": GATED.format("old")})
    (graphs / "g.yaml").write_text(GATED_YAML)
    with TestClient(create_app(pkg, graphs)) as c, c.websocket_connect("/api/events") as ws:
        run_id = c.post("/api/graphs/g/runs", json={"inputs": ""}).json()["run_id"]
        wait_node(ws)  # a running; b has not started yet
        (pkg / "m.py").write_text(GATED.format("newer"))
        reload(c)
        gate.set()
        assert wait_run(ws, run_id)["status"] == "ok"
        assert c.get(f"/api/runs/{run_id}/nodes/b/1").json()["outputs"]["b"]["repr"] == "'old'"
        run2 = c.post("/api/graphs/g/runs", json={"inputs": ""}).json()["run_id"]
        assert wait_run(ws, run2)["status"] == "ok"
        assert c.get(f"/api/runs/{run2}/nodes/b/1").json()["outputs"]["b"]["repr"] == "'newer'"


def test_reload_ignores_stale_bytecode(graphs, make_pkg):
    pkg = make_pkg(
        "sp", {"m.py": "from vgraph import node\n\n@node\ndef f() -> str:\n    return 'aa'\n"}
    )
    with TestClient(create_app(pkg, graphs)) as c:
        st = (pkg / "m.py").stat()
        (pkg / "m.py").write_text((pkg / "m.py").read_text().replace("aa", "bb"))
        os.utime(pkg / "m.py", ns=(st.st_atime_ns, st.st_mtime_ns))  # same size, same mtime
        reload(c)
        fn = c.app.state.vgraph.registry.functions["sp.m:f"].fn  # type: ignore[attr-defined]
        assert fn() == "bb"


def test_reload_picks_up_helper_modules(graphs, make_pkg):
    d = make_pkg(
        "hd",
        {
            "helpers.py": "def val():\n    return 'one'\n",
            "steps.py": (
                "import helpers\nfrom vgraph import node\n\n"
                "@node\ndef f() -> str:\n    return helpers.val()\n"
            ),
        },
        package=False,
    )
    with TestClient(create_app(d, graphs)) as c:
        (d / "helpers.py").write_text("def val():\n    return 'two!'\n")
        reload(c)
        assert c.app.state.vgraph.registry.functions["steps:f"].fn() == "two!"  # type: ignore[attr-defined]


def test_reload_with_errors_keeps_functions(graphs, make_pkg):
    pkg = make_pkg(
        "bp", {"m.py": "from vgraph import node\n\n@node\ndef f() -> int:\n    return 1\n"}
    )
    with TestClient(create_app(pkg, graphs)) as c:
        (pkg / "m.py").write_text("raise RuntimeError('oops')\n")
        reload(c)
        out = c.get("/api/functions").json()
        assert [f["ref"] for f in out["functions"]] == ["bp.m:f"]
        assert "oops" in out["errors"][0]["message"]


def test_crashed_run_is_marked_failed(client, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("engine bug")

    monkeypatch.setattr("vgraph.server.app.execute", boom)
    with client.websocket_connect("/api/events") as ws:
        run_id = client.post("/api/graphs/retry/runs", json={"inputs": ""}).json()["run_id"]
        assert wait_run(ws, run_id)["status"] == "failed"
    assert client.get(f"/api/runs/{run_id}").json()["status"] == "failed"


def test_put_leaves_no_temp_files(client, graphs):
    client.put("/api/graphs/t", json={"vgraph": 1, "nodes": {}})
    assert sorted(p.name for p in graphs.iterdir()) == ["retry.yaml", "t.yaml"]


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
