# Getting started

```bash
uv add vgraph        # or: pip install vgraph
```

The examples below use paths relative to a checkout of the repository: run the commands
from its root.

Requires Python 3.12 or newer.

## 1. Write functions

Decorate typed functions with `@node` (or `@branch`). This is `examples/flows/ingest.py`
(abridged):

```python
@node
async def read_input(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(path)
    return path


@node(out="table")
async def parse_json(path: Path) -> Table:
    return json.loads(path.read_text())
```

## 2. Serve the editor

```bash
vgraph serve examples/flows --graphs examples/graphs
```

The target is a module, a package or a directory (imported recursively). Point a
directory target at the folder holding your flows, not the project root: every `.py`
under it is imported (hidden folders and `site-packages` excepted). The server
binds to `127.0.0.1` only and opens your browser; use `--port` to change the port
(default 8765) and `--no-browser` to skip opening it. Drag functions from the palette,
connect them, save, then press Run. See [UI](ui.md).

## 3. Or write the YAML by hand

`examples/graphs/ingest.yaml`:

```yaml
vgraph: 1
nodes:
  read_input:
    fn: flows.ingest:read_input
    next: [by_format]
  by_format:
    fn: flows.ingest:by_format
    next: {CSV: parse_csv, JSON: parse_json}
  parse_csv: {fn: "flows.ingest:parse_csv", next: [merge]}
  parse_json: {fn: "flows.ingest:parse_json", next: [merge]}
  merge: {fn: "flows.ingest:merge"}
```

## 4. Run it from Python

```python
from vgraph import load

graph = load("examples/graphs/ingest.yaml", functions="examples/flows")
result = graph.run(path="examples/data/sales.csv")

result.run_id                         # UUID of this run
result.status                         # RunStatus.OK / FAILED / STOPPED
result.outputs["merge"]["merge"]      # outputs[node][name] of terminal nodes
result.executions["parse_csv"]        # every execution of a node, in order
```

- `load` raises `GraphValidationError` (with `.issues`) if the graph is invalid.
- `run` raises `InputError` if the inputs are missing or do not match the declared
  types. Inputs go through the same pydantic validation as the UI.
- Inside an event loop use `await graph.arun(...)`.
