import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from vgraph.compile import compile_graph
from vgraph.model import parse_graph_yaml
from vgraph.registry import Registry, ref_of


def _compile_yaml(text: str, *fns: Callable[..., Any]):
    """Parse + compile ``text``; a bare ``fn: name`` refers to the given function by name."""
    graph = parse_graph_yaml(text)
    refs = {f.__name__: ref_of(f) for f in fns}
    for spec in graph.nodes.values():
        spec.fn = refs.get(spec.fn, spec.fn)
    return compile_graph(graph, Registry.of(*fns))


@pytest.fixture
def compile_yaml():
    return _compile_yaml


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
