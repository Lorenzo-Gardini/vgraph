import asyncio
import sys

from watchfiles import Change

from vgraph.registry import discover
from vgraph.server import watch as watch_mod
from vgraph.server.state import AppState
from vgraph.server.watch import handle_changes, watch_roots

FN = "from vgraph import node\n\n@node\ndef {n}() -> int:\n    return 1\n"


def changes(*paths):
    return {(Change.modified, str(p)) for p in paths}


def listen(state):
    q: asyncio.Queue = asyncio.Queue()
    state.subscribers.add(q)
    return q


def drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def test_py_change_reloads_once_and_picks_up_function(tmp_path, make_pkg):
    d = make_pkg("wp", {"m.py": FN.format(n="a")})
    state = AppState(d, tmp_path / "g")
    q = listen(state)
    (d / "m.py").write_text(FN.format(n="b"))
    handle_changes(state, changes(d / "m.py", d / "__init__.py"))
    assert "wp.m:b" in state.registry.functions
    assert drain(q) == [{"type": "registry_changed"}]


def test_broken_edit_keeps_functions_and_reports(tmp_path, make_pkg):
    d = make_pkg("wp2", {"m.py": FN.format(n="a")})
    state = AppState(d, tmp_path / "g")
    (d / "m.py").write_text("def (:\n")
    handle_changes(state, changes(d / "m.py"))
    assert "wp2.m:a" in state.registry.functions
    assert [e.module for e in state.registry_errors] == ["wp2.m"]


def test_yaml_and_irrelevant_changes(tmp_path, make_pkg):
    d = make_pkg("wp3", {})
    g = tmp_path / "g"
    g.mkdir()
    state = AppState(d, g)
    q = listen(state)
    handle_changes(
        state,
        changes(
            g / "a.yaml",
            g / "a.yaml",
            g / "sub" / "b.yaml",
            d / "__pycache__" / "x.py",
            g / "n.txt",
        ),
    )
    assert drain(q) == [{"type": "graph_changed", "name": "a"}]


def test_watch_roots_for_module_name(tmp_path, make_pkg):
    d = make_pkg("wp4", {"m.py": FN.format(n="a")})
    sys.path.insert(0, str(d.parent))
    state = AppState("wp4", tmp_path)
    assert watch_roots(state) == [d, tmp_path]


def test_sys_exit_at_import_is_an_issue(tmp_path, make_pkg):
    d = make_pkg("wp5", {"m.py": "import sys\nsys.exit(3)\n"})
    reg = discover(d)
    assert [i.module for i in reg.issues] == ["wp5.m"]


async def test_watch_survives_a_failing_batch(tmp_path, make_pkg, monkeypatch):
    d = make_pkg("wp6", {"m.py": FN.format(n="a")})
    g = tmp_path / "g"
    g.mkdir()
    state = AppState(d, g)
    q = listen(state)

    async def fake_awatch(*_roots, stop_event):
        yield changes(d / "m.py")
        yield changes(g / "a.yaml")

    def boom():
        raise RuntimeError("boom")

    monkeypatch.setattr(watch_mod, "awatch", fake_awatch)
    monkeypatch.setattr(state, "reload", boom)
    await watch_mod.watch(state, asyncio.Event())
    assert drain(q) == [{"type": "graph_changed", "name": "a"}]
