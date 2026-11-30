# Exceptions as values

A node that raises becomes **failed** (red). Its traceback is kept and each of its
outputs is replaced by the exception, which flows along the same edges. A consumer
receives it only if the parameter type accepts it.

```python
@node
async def merge(table: Table | CsvError) -> Report:
    if isinstance(table, CsvError):
        return Report(0, f"skipped: {table}")
    return Report(len(table), f"{len(table)} rows")
```

Running `ingest` on `examples/data/broken.csv` turns `parse_csv` red, yet the run is
**ok** because `merge` handled the error.

## Rules

1. A failed predecessor counts as finished for the [join rule](joins.md).
2. A node with a failed predecessor `P` runs only if it reads at least one output of
   `P` **and** every output of `P` it reads accepts the exception (`isinstance`
   against the annotation, e.g. `Table | CsvError` or `Table | Exception`).
   Otherwise it is skipped with `upstream failed: P`. An ordering-only edge is
   skipped; accepting the error for `table` but requiring `n_rows: int` is skipped.
3. Only **direct successors** can handle a failure. A node skipped for
   `upstream failed` does not pass the exception on. A node skipped because a binding
   resolved to a failure from a non-direct predecessor makes the run **failed**, even
   if another node handled it.
4. A failing `@branch` sends the exception to all its exits through its output named
   after the function, for example `by_format: Fmt | ValueError`. A `-> None` node has
   no outputs, so its failure cannot be handled; return something to make it handleable.
5. The run **fails** iff at least one failed node was not handled by a direct
   successor. A failed terminal node is unhandled.

`KeyboardInterrupt`, `SystemExit` and `CancelledError` are never captured.
There is no fail-fast: independent branches keep running after a failure.
