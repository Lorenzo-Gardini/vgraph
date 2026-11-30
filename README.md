<div align="center">

<h1>vgraph</h1>

<p><strong>Typed Python functions in, a live graph out.</strong></p>

<p>
  <a href="https://pypi.org/project/vgraph/"><img alt="PyPI" src="https://img.shields.io/pypi/v/vgraph?logo=pypi&logoColor=white"></a>
  <img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white">
  <a href="https://github.com/Lorenzo-Gardini/vgraph/blob/main/LICENSE"><img alt="License Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-blue"></a>
  <a href="https://github.com/Lorenzo-Gardini/vgraph/actions/workflows/ci.yml?query=branch%3Amain"><img alt="CI" src="https://github.com/Lorenzo-Gardini/vgraph/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://lorenzo-gardini.github.io/vgraph/"><img alt="Docs" src="https://img.shields.io/badge/docs-mkdocs-526CFE?logo=materialformkdocs&logoColor=white"></a>
</p>

<p>Compose small, typed functions into a graph, then run it and watch it execute in a
local editor with AWS Step Functions style colours.</p>

<img alt="vgraph running the ingest graph: nodes turn blue while running, then green, red or grey" src="https://raw.githubusercontent.com/Lorenzo-Gardini/vgraph/main/docs/assets/demo.gif" width="800">

</div>

## ✨ Why vgraph

- **Almost no glue code.** Functions are wired by parameter name and type. No state
  dictionary, no condition strings.
- **Mistakes are caught early.** Typos, missing inputs, unhandled branch values and
  ambiguous data fail when the graph is loaded, not halfway through a run.
- **Everything is inspectable.** Every execution of every node keeps its inputs,
  outputs, error, traceback and skip reason.
- **Plain files.** Graphs are small, diff-friendly YAML files, runnable from Python
  without the UI.

## 📦 Install

```bash
uv add vgraph        # or: pip install vgraph
```

Requires Python 3.12 or newer.

## 🚀 Quick start

**1. Write functions.** Decorate typed functions with `@node` or `@branch`. From
[`examples/flows/ingest.py`](https://github.com/Lorenzo-Gardini/vgraph/blob/main/examples/flows/ingest.py) (abridged):

```python
from vgraph import branch, node


@node
async def read_input(path: Path) -> Path:
    if not path.exists():
        raise FileNotFoundError(path)
    return path


@branch
async def by_format(path: Path) -> Fmt:  # Fmt.CSV or Fmt.JSON picks the next node
    return Fmt(path.suffix[1:])


@node(out="table")
async def parse_json(path: Path) -> Table:
    return json.loads(path.read_text())
```

**2. Draw the graph** in the editor, or write the YAML by hand:

```bash
vgraph serve examples/flows --graphs examples/graphs
```

```yaml
# examples/graphs/ingest.yaml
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

**3. Run it** with ▶ Run in the editor, or from Python:

```python
from vgraph import load

graph = load("examples/graphs/ingest.yaml", functions="examples/flows")
result = graph.run(path="examples/data/sales.csv")

result.status  # RunStatus.OK
result.outputs["merge"]["merge"]  # outputs[node][name] of terminal nodes
result.executions["parse_csv"]  # every execution of a node, in order
```

Run the commands from the root of a checkout: the examples use relative paths.

## 🧩 Concepts at a glance

**Branch.** A `@branch` returns an `Enum` member; each member is an exit. Exits not
taken are skipped (dark grey).

```python
class Fmt(Enum):
    CSV = "csv"
    JSON = "json"


@branch
async def by_format(path: Path) -> Fmt:
    return Fmt(path.suffix[1:])
```

**Join.** One rule for every node, no barrier node: a node waits until all its
predecessors have finished, and is skipped if all of them were skipped. `merge` waits
for both parsers; only one of them runs, so `merge` runs.
[Details](https://lorenzo-gardini.github.io/vgraph/concepts/joins/).

**Exceptions as values.** A node that raises turns red and its outputs become the
exception. A successor whose type accepts it handles it, and the run stays ok:

```python
@node
async def merge(table: Table | CsvError) -> Report:
    if isinstance(table, CsvError):
        return Report(0, f"skipped: {table}")
    return Report(len(table), f"{len(table)} rows")
```

**Loops.** Cycles are do-while shaped: the back edge leaves a branch exit. A value fed
back from later in the loop needs a default for the first pass:

```python
@node
async def download(feedback: str = "") -> int:  # "" on the first pass
    return len(feedback) + 1
```

```yaml
  check:
    fn: flows.retry:check
    next: {RETRY: download, DONE: publish}
```

## 🖼️ Screenshots

<table>
  <tr>
    <td width="50%"><img alt="The editor: function palette, graph canvas and live validation" src="https://raw.githubusercontent.com/Lorenzo-Gardini/vgraph/main/docs/assets/editor.png"></td>
    <td width="50%"><img alt="The node panel of a failed node with its error, traceback, inputs and outputs" src="https://raw.githubusercontent.com/Lorenzo-Gardini/vgraph/main/docs/assets/node-panel.png"></td>
  </tr>
  <tr>
    <td align="center">Editor: palette, canvas, live validation</td>
    <td align="center">A failed node: error, traceback, inputs, outputs</td>
  </tr>
  <tr>
    <td colspan="2"><img alt="A loop that ran three times: ×3 badges and the #1 to #3 execution picker" src="https://raw.githubusercontent.com/Lorenzo-Gardini/vgraph/main/docs/assets/loop.png"></td>
  </tr>
  <tr>
    <td colspan="2" align="center">A loop: every pass is recorded, <code>#1…#3</code></td>
  </tr>
</table>

## 📚 Documentation

The full documentation lives at
**[lorenzo-gardini.github.io/vgraph](https://lorenzo-gardini.github.io/vgraph/)**:
[getting started](https://lorenzo-gardini.github.io/vgraph/getting-started/),
[concepts](https://lorenzo-gardini.github.io/vgraph/concepts/nodes/),
[YAML format](https://lorenzo-gardini.github.io/vgraph/yaml-format/),
[UI](https://lorenzo-gardini.github.io/vgraph/ui/) and the
[API reference](https://lorenzo-gardini.github.io/vgraph/reference/).

## 🤝 Contributing

```bash
uv sync
uv run pytest
uv run ruff check && uv run ruff format --check
uv run pyright
cd ui && npm ci && npm test && npm run typecheck && npm run build
```

Work on a branch, write tests first, open a PR, wait for green CI and rebase-merge.
Use conventional commits: release-please builds releases from them. See
[`AGENTS.md`](https://github.com/Lorenzo-Gardini/vgraph/blob/main/AGENTS.md) for the architecture and the invariants. To regenerate the
images above, run `uv run python scripts/record_demo.py`.

## 📄 License

[Apache-2.0](https://github.com/Lorenzo-Gardini/vgraph/blob/main/LICENSE)
