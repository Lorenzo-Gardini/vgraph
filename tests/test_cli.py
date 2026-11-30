import sys
import webbrowser

import uvicorn

from vgraph import cli
from vgraph.server.app import create_app


def test_serve_binds_loopback_and_creates_graphs_dir(tmp_path, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: calls.append(kw))
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    g = tmp_path / "newgraphs"
    assert cli.main(["serve", "examples/flows", "--graphs", str(g), "--no-browser"]) == 0
    assert calls == [{"host": "127.0.0.1", "port": 8765}]
    assert g.is_dir() and not opened


def test_serve_opens_browser(tmp_path, monkeypatch):
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: None)
    timers = []
    monkeypatch.setattr(
        cli.threading,
        "Timer",
        lambda *a: timers.append(a) or type("T", (), {"start": lambda s: None})(),
    )
    cli.main(["serve", "examples/flows", "--graphs", str(tmp_path), "--port", "9000"])
    assert timers[0][2] == ["http://127.0.0.1:9000/"]


def test_no_command_prints_help(capsys):
    assert cli.main([]) == 2
    assert "serve" in capsys.readouterr().out


def test_uvicorn_has_a_websocket_implementation(tmp_path):
    # Without websockets/wsproto installed uvicorn answers 404 on /api/events.
    cfg = uvicorn.Config(create_app("examples/flows", tmp_path))
    cfg.load()
    assert cfg.ws_protocol_class is not None


def test_serve_imports_a_module_from_the_cwd(tmp_path, monkeypatch):
    # The console script puts its bin/ directory, not the cwd, on sys.path.
    (tmp_path / "vg_cwd_mod.py").write_text(
        "from vgraph import node\n\n@node\ndef f() -> int:\n    return 1\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p not in ("", str(tmp_path))])
    apps = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: apps.append(app))
    try:
        cli.main(["serve", "vg_cwd_mod", "--graphs", str(tmp_path / "g"), "--no-browser"])
    finally:
        sys.modules.pop("vg_cwd_mod", None)
    assert list(apps[0].state.vgraph.registry.functions) == ["vg_cwd_mod:f"]
