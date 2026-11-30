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
