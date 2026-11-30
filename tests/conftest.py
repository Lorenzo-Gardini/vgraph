from collections.abc import Callable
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
