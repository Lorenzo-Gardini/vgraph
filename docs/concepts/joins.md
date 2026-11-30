# Join rule

One rule covers every node; there is no special barrier node.

- A node with several outgoing edges starts all its successors **in parallel**.
- A node is **decided** when all its forward predecessors have finished (ok, failed
  or skipped). It is **skipped** if all of them are skipped; otherwise it runs, with
  failed predecessors following the [exceptions-as-values](errors.md) rules.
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
| `all predecessors skipped` | nothing upstream ran, and no predecessor gave a reason |
| `missing input: p` | a binding resolved to nothing at run time |
| `stopped by user` | the run was stopped before the node started |

When all predecessors are skipped, the node inherits the first predecessor's reason if
they carry one: a direct successor of a branch exit not taken shows
`branch not taken (x=MEMBER)`. The literal `all predecessors skipped` appears when a
predecessor was skipped without a reason, and for nodes that never started when a run
ends. `upstream failed`, `missing input` and `stopped by user` are set where they
happen.

## Ambiguity

If two producers of the same name both reach a consumer and are not on mutually
exclusive branch arms, validation fails naming both producers. The analysis is
conservative: it never misses a real conflict.
