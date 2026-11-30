# YAML format

```yaml
vgraph: 1                      # format version
nodes:
  read_input:
    fn: flows.ingest:read_input
    next: [by_format]
  by_format:                   # @branch: next maps Enum member name -> node id
    fn: flows.ingest:by_format
    next: {CSV: parse_csv, JSON: parse_json}
  merge: {fn: "flows.ingest:merge"}   # no next: terminal
```

- Keys of `nodes` are node ids (default: the function name, with `_2`, `_3` on reuse).
- `fn` is `package.module:function`.
- `next` is a list for `@node` and a map for `@branch`; every member must be mapped.
- There are no positions, constants or layout data.
- A JSON Schema ships with the package (`graph.schema.json`) for editor completion.
- Validation on load covers: unknown `fn`, unknown ids in `next`, branch coverage, back
  edges only from branches, resolvable inputs on every path, type compatibility, name
  conflicts. Errors carry the node id or edge. Annotation errors in your functions are
  reported by the registry as import issues, appended as context to
  `GraphValidationError`.

Saving from the UI rewrites the file canonically (deterministic key order); comments
are not preserved.
