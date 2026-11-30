"""The `vgraph` command line."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from vgraph.server.app import create_app

HOST = "127.0.0.1"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vgraph")
    sub = parser.add_subparsers(dest="command")
    serve = sub.add_parser(
        "serve", help="serve the graph editor for a module, package or directory"
    )
    serve.add_argument("target")
    serve.add_argument("--graphs", type=Path, default=Path("graphs"))
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    if args.command != "serve":
        parser.print_help()
        return 2
    if os.getcwd() not in sys.path:  # console scripts put their bin/ there instead
        sys.path.insert(0, os.getcwd())
    args.graphs.mkdir(parents=True, exist_ok=True)
    if not args.no_browser:
        timer = threading.Timer(1.0, webbrowser.open, [f"http://{HOST}:{args.port}/"])
        timer.daemon = True
        timer.start()
    uvicorn.run(create_app(args.target, args.graphs), host=HOST, port=args.port)
    return 0
