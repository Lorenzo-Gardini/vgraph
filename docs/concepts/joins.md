# Join rule

One rule covers every node; there is no special barrier node.

- A node with several outgoing edges starts all its successors **in parallel**.
- A node **runs** when all its forward predecessors have finished (ok, failed or
  skipped) and at least one is ok (or it is an entry node).
- If all predecessors are skipped, the node is skipped too: `all predecessors skipped`.

In `ingest.yaml`, `merge` waits for `parse_csv` and `parse_json`. Only one of them
runs; the other is skipped, so `merge` runs.

## Skip reasons

| Reason | Meaning |
|---|---|
| `branch not taken (x=MEMBER)` | an exit of a branch that chose another member |
| `upstream failed: X` | a predecessor failed and this node does not handle it |
| `all predecessors skipped` | nothing upstream ran |
| `missing input: p` | a binding resolved to nothing at run time |
| `stopped by user` | the run was stopped before the node started |

## Ambiguity

If two producers of the same name both reach a consumer and are not on mutually
exclusive branch arms, validation fails naming both producers. The analysis is
conservative: it never misses a real conflict.
