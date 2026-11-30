# Nodes

A node is a plain function decorated with `@node`. `def` and `async def` both work;
sync functions run in a thread pool, async ones are awaited.

**Annotations are mandatory** for every parameter and the return type. A missing one
raises when the module is imported, naming the function.

## Outputs

| Return type | Outputs |
|---|---|
| `dataclass`, `NamedTuple` or pydantic `BaseModel` | one output per field |
| anything else | one output named after the function, or `out="name"` |
| `None` | none (side-effect node) |

From `examples/flows/ingest.py`:

```python
@dataclass
class Parsed:
    table: Table
    n_rows: int


@node
async def parse_csv(path: Path) -> Parsed:  # outputs: table, n_rows
    ...


@node(out="table")
async def parse_json(path: Path) -> Table:  # outputs: table
    ...
```

A function's identity in YAML is `package.module:function`.
