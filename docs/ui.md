# UI

```bash
vgraph serve examples/flows --graphs examples/graphs
```

![The editor: function palette, graph canvas and live validation](assets/editor.png)

The server listens on `127.0.0.1` only because it executes your code; it also refuses
requests whose `Host` is not `127.0.0.1`/`localhost` and changes or live events
requested by pages from other sites. Edits to `.py`
files hot reload the registry (stale bytecode is handled, and the last good registry
is kept if an import fails); edits to graph YAML files reload the graph. Run history
survives reloads.

- **Palette:** functions grouped by module, searchable, with signature summary.
- **Canvas:** drag to connect; branch nodes have one handle per member; live
  validation with a clickable error list. Invalid graphs can be saved, but Run is
  disabled while the graph is invalid or has unsaved edits.
- **Run dialog:** YAML pre-filled with the inferred inputs; errors shown inline.
- **Colours:** pending grey, running blue, ok green, failed red, skipped dark grey.
- **Node panel:** status, duration, inputs, outputs, error and traceback, skip reason,
  and an execution selector `#1…#N`. Values are shown with a truncated `repr` (4096
  characters).
- **History:** the last 20 runs per graph, in memory.
- **Stop:** unstarted nodes are skipped (`stopped by user`); running nodes finish.

![The node panel of a failed node with its error, traceback, inputs and outputs](assets/node-panel.png)
