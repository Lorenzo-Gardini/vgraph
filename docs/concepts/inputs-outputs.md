# Inputs and outputs

Wiring is by name and type: a parameter `x: T` receives the value named `x` produced
by an upstream node. There is nothing to connect by hand beyond the order of the nodes.

```python
@node
async def read_input(path: Path) -> Path: ...          # produces "read_input"

@branch
async def by_format(path: Path) -> Fmt: ...            # reads "path"
```

## Rules

- **No shadowing.** On any path to a consumer, a name has at most one producer. The
  exception is producers on mutually exclusive branch arms (only one can run), such
  as `parse_csv` and `parse_json` both producing `table`. If you chain two producers
  of the same name, rename an output, for example `drop_nulls(table) -> clean_table`
  or `@node(out="clean_table")`. The validation error suggests this.
- **Defaults.** If no upstream produces a parameter, its Python default is used.
- **Graph inputs.** A parameter produced by no upstream and without a default is a
  graph input, inferred automatically. A parameter produced by no upstream but with a
  default becomes an optional graph input. If several nodes read the same optional
  input with different defaults, all of them get the default of the first of those
  nodes in the graph file.
- **Graph outputs.** The outputs of terminal nodes (no `next`), keyed by node id:
  `result.outputs["merge"]["merge"]`.
- **Types** are checked statically between producer and consumer, best effort
  (`issubclass`, union membership, generic origin; `Any` matches everything).
- **Missing inputs** are checked against branch-exit scenarios: every consumer must
  have its input available for each combination of branch exits that can reach it.
  A plain parallel join is fine.

## Run inputs

In the UI the run dialog takes YAML; from Python pass keyword arguments. The text is
parsed with PyYAML's `BaseLoader` (everything is a string, so `no` stays `"no"`) and
then coerced by pydantic from the declared types. `null`, `Null`, `NULL` and `~` become `None` only
for optional inputs. Malformed YAML is reported with line and column (HTTP 422 from
the API).
