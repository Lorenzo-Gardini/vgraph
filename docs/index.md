# vgraph

Compose small, typed Python functions into a graph, run it, and watch it execute
in a local web UI with AWS Step Functions style colours.

![vgraph running the ingest graph: nodes turn blue while running, then green, red or grey](assets/demo.gif)

- **Almost no glue code.** Functions are wired by parameter name and type. There is
  no state dictionary and there are no condition strings.
- **Mistakes are caught early.** Typos, missing inputs, unhandled branch values and
  ambiguous data fail when the graph is loaded, not halfway through a run.
- **Everything is inspectable.** Every execution of every node keeps its inputs,
  outputs, error and skip reason.
- **Plain files.** Graphs are small, diff-friendly YAML files, runnable from Python.

```python
from vgraph import load

result = load("examples/graphs/ingest.yaml", functions="examples/flows").run(
    path="examples/data/sales.csv"
)
print(result.status, result.outputs["merge"]["merge"].summary)
```

Start with [Getting started](getting-started.md).
