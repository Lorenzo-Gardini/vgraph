# Join rule

One rule covers every node; there is no special barrier node.

- A node with several outgoing edges starts all its successors **in parallel**.
- A node is **decided** when all its forward predecessors have finished (ok, failed
  or skipped). It is **skipped** if all of them are skipped; otherwise the
  [exceptions-as-values](errors.md) rules decide (it runs, or is skipped with
  `upstream failed: …` or `missing input: p`).
  Entry nodes just run.

In `ingest.yaml`, `merge` waits for `parse_csv` and `parse_json`. Only one of them
runs; the other is skipped, so `merge` runs. With `examples/data/broken.csv`,
`parse_csv` fails and `parse_json` is skipped: no predecessor is ok, yet `merge`
runs because it handles the failure.

## Skip reasons

| Reason | Meaning |
|---|---|
| `branch not taken (x=MEMBER)` | an exit of a branch that chose another member |
| `upstream failed: X` | a predecessor failed and this node does not handle it |
| `all predecessors skipped` | nothing upstream ran (see below) |
| `missing input: p` | a binding resolved to nothing at run time |
| `stopped by user` | the run was stopped before the node started |

A node whose forward predecessors are all skipped is skipped. If every one of them
reached it through a branch exit that was not taken, it gets the first predecessor's branch
reason (`branch not taken (x=MEMBER)`); otherwise `all predecessors skipped`. Nodes that never
started get `stopped by user` after a Stop, or `all predecessors skipped` otherwise.

## Ambiguity

If two producers of the same name both reach a consumer and are not on mutually
exclusive branch arms, validation fails naming both producers. The analysis is
conservative: it never misses a real conflict.
