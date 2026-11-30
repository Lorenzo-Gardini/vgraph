# Branches

A branch is a function decorated with `@branch` that returns an `Enum` member. Each
member is an exit; the returned member selects which successor runs. The value is also
available as an output named after the function.

```python
class Fmt(Enum):
    CSV = "csv"
    JSON = "json"


@branch
async def by_format(path: Path) -> Fmt:
    return Fmt(path.suffix[1:])  # unknown suffix -> ValueError -> red node
```

In YAML `next` is a map from member **name** to node id. Every member must be mapped,
and several members may point to the same node:

```yaml
  by_format:
    fn: flows.ingest:by_format
    next: {CSV: parse_csv, JSON: parse_json}
```

Exits not taken are skipped with the reason `branch not taken (by_format=JSON)`.
`parse_csv` and `parse_json` both produce `table`; that is allowed because they sit on
mutually exclusive arms.
