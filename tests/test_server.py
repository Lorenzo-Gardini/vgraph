import os
import shutil
import sys
import threading
import types
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import WebSocketDisconnect
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

import vgraph
from vgraph.engine import Execution, Status
from vgraph.server.app import create_app
from vgraph.server.views import execution_view, safe_repr

ROOT = Path(__file__).resolve().parent.parent
RETRY = (ROOT / "examples/graphs/retry.yaml").read_text()
LOCAL = "http://127.0.0.1"  # the default "testserver" host is refused
WS = "ws://127.0.0.1/api/events"  # websocket_connect ignores base_url


@pytest.fixture
def graphs(tmp_path):
    d = tmp_path / "graphs"
    d.mkdir()
    shutil.copy(ROOT / "examples/graphs/retry.yaml", d)
    return d


@pytest.fixture
def client(graphs):
    with TestClient(create_app(ROOT / "examples/flows", graphs), base_url=LOCAL) as c:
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


def test_foreign_host_rejected(client):
    assert client.get("/api/graphs", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/graphs", headers={"host": "localhost:5173"}).status_code == 200


EMPTY = {"vgraph": 1, "nodes": {}}


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://127.0.0.1.evil.example", "null"]
)
def test_foreign_origin_cannot_write(client, graphs, origin):
    h = {"origin": origin}
    assert client.put("/api/graphs/x", json=EMPTY, headers=h).status_code == 403
    assert client.post("/api/graphs/retry/runs", json={"inputs": ""}, headers=h).status_code == 403
    assert client.delete("/api/graphs/retry", headers=h).status_code == 403
    assert not (graphs / "x.yaml").exists() and (graphs / "retry.yaml").exists()


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8765", "http://localhost:5173", None])
def test_local_or_missing_origin_can_write(client, origin):
    h = {"origin": origin} if origin else {}
    assert client.put("/api/graphs/x", json=EMPTY, headers=h).status_code == 200


def test_ws_rejects_foreign_origin_and_host(client):
    evil = {"origin": "https://evil.example"}
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(WS, headers=evil):
        pass
    assert e.value.code == 1008  # uvicorn answers a close before accept with HTTP 403
    with (
        pytest.raises(WebSocketDenialResponse) as denied,
        client.websocket_connect("ws://evil.example/api/events"),
    ):
        pass
    assert denied.value.status_code == 400


def test_ws_accepts_local_origin(client):
    with client.websocket_connect(WS, headers={"origin": "http://localhost:5173"}) as ws:
        client.put("/api/graphs/x", json=EMPTY)
        assert recv(ws) == {"type": "graph_changed", "name": "x"}


def test_unparsable_graph_file_is_422(client, graphs):
    (graphs / "dup.yaml").write_text("vgraph: 1\nnodes:\n  a: {fn: m:f}\n  a: {fn: m:g}\n")
    r = client.get("/api/graphs/dup")
    assert r.status_code == 422 and "duplicate key 'a'" in r.json()["detail"]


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
    with client.websocket_connect(WS) as ws:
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
    with (
        TestClient(create_app(pkg, graphs), base_url=LOCAL) as c,
        c.websocket_connect(WS) as ws,
    ):
        run_id = c.post("/api/graphs/g/runs", json={"inputs": ""}).json()["run_id"]
        wait_node(ws)  # a is running, blocked on the gate
        assert c.post(f"/api/runs/{run_id}/stop").status_code == 202
        gate.set()
        assert wait_run(ws, run_id)["status"] == "stopped"
        assert c.get(f"/api/runs/{run_id}").json()["status"] == "stopped"


def test_reload_mid_run_keeps_old_code(graphs, make_pkg, gate):
    pkg = make_pkg("gp", {"m.py": GATED.format("old")})
    (graphs / "g.yaml").write_text(GATED_YAML)
    with (
        TestClient(create_app(pkg, graphs), base_url=LOCAL) as c,
        c.websocket_connect(WS) as ws,
    ):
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
    with TestClient(create_app(pkg, graphs), base_url=LOCAL) as c:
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
    with TestClient(create_app(d, graphs), base_url=LOCAL) as c:
        (d / "helpers.py").write_text("def val():\n    return 'two!'\n")
        reload(c)
        assert c.app.state.vgraph.registry.functions["steps:f"].fn() == "two!"  # type: ignore[attr-defined]


@pytest.mark.parametrize("venv", [".venv", "venv"])
def test_reload_keeps_third_party_modules_in_a_venv_under_the_target(
    graphs, make_pkg, monkeypatch, venv
):
    step = (
        "import vg_third_party\nfrom vgraph import node\n\n@node\ndef f() -> int:\n    return 1\n"
    )
    d = make_pkg("proj", {"steps.py": step}, package=False)
    site = d / venv / "lib" / "python3.12" / "site-packages"
    site.mkdir(parents=True)
    (site / "vg_third_party.py").write_text("")
    monkeypatch.syspath_prepend(str(site))
    with TestClient(create_app(d, graphs), base_url=LOCAL) as c:
        third = sys.modules["vg_third_party"]
        assert c.get("/api/functions").json()["errors"] == []
        reload(c)
        assert sys.modules["vg_third_party"] is third
        assert list(c.app.state.vgraph.registry.functions) == ["steps:f"]  # type: ignore[attr-defined]


def test_reload_with_errors_keeps_functions(graphs, make_pkg):
    pkg = make_pkg(
        "bp", {"m.py": "from vgraph import node\n\n@node\ndef f() -> int:\n    return 1\n"}
    )
    with TestClient(create_app(pkg, graphs), base_url=LOCAL) as c:
        (pkg / "m.py").write_text("raise RuntimeError('oops')\n")
        reload(c)
        out = c.get("/api/functions").json()
        assert [f["ref"] for f in out["functions"]] == ["bp.m:f"]
        assert "oops" in out["errors"][0]["message"]


def test_crashed_run_is_marked_failed(client, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("engine bug")

    monkeypatch.setattr("vgraph.server.app.execute", boom)
    with client.websocket_connect(WS) as ws:
        run_id = client.post("/api/graphs/retry/runs", json={"inputs": ""}).json()["run_id"]
        assert wait_run(ws, run_id)["status"] == "failed"
    assert client.get(f"/api/runs/{run_id}").json()["status"] == "failed"


def test_put_leaves_no_temp_files(client, graphs):
    client.put("/api/graphs/t", json={"vgraph": 1, "nodes": {}})
    assert sorted(p.name for p in graphs.iterdir()) == ["retry.yaml", "t.yaml"]


def test_static_mounted_only_when_built(client):
    built = (Path(vgraph.__file__).parent / "static" / "index.html").exists()
    assert client.get("/").status_code == (200 if built else 404)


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
