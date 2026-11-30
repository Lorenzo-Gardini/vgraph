"""vgraph: typed function graphs with a local web UI."""

from importlib.metadata import version

from vgraph.api import Graph, GraphValidationError, load
from vgraph.engine import RunResult, RunStatus, Status
from vgraph.inputs import InputError
from vgraph.registry import branch, node

__version__ = version("vgraph")

__all__ = [
    "node",
    "branch",
    "load",
    "Graph",
    "GraphValidationError",
    "InputError",
    "RunResult",
    "RunStatus",
    "Status",
    "__version__",
]
