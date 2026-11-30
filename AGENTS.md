# AGENTS.md

vgraph: typed Python function graphs with an AWS-Step-Functions-like local UI.
Python >= 3.12, uv, English everywhere (code, docs, errors, commits).

## Commands

```bash
uv sync                                   # install
uv run pytest                             # tests (+ coverage)
uv run ruff check && uv run ruff format --check
uv run pyright
cd ui && npm ci && npm test && npm run typecheck && npm run build   # build writes src/vgraph/static
uv run mkdocs serve                       # docs preview
uv run mkdocs build --strict              # must pass (CI)
uv run vgraph serve examples/flows --graphs examples/graphs
```

## Layout

```
src/vgraph/
  __init__.py        public API re-exports + __version__
  typing_utils.py    annotation helpers (outputs, accepts, compatibility)
  registry.py        @node, @branch, Param, FunctionSpec, Registry, discover
  model.py           GraphFile/NodeSpec pydantic models, YAML parse/dump, JSON schema
  graph.schema.json  exported JSON Schema (checked by a test)
  topology.py        Edge, Topology: back edges, ancestors, dominators, exclusivity
  compile.py         Issue, Binding, CompiledGraph, compile_graph (all validation)
  inputs.py          InputError, input_skeleton, parse_inputs, coerce_inputs
  engine.py          Status, RunStatus, Execution, events, RunResult, execute
  api.py             Graph, GraphValidationError, load
  server/            views.py (JSON views), state.py (AppState, history, WS hub),
                     watch.py (hot reload), app.py (create_app: REST + WS + static)
  cli.py             argparse `vgraph serve`
  static/            built UI (git-ignored, shipped in the wheel)
ui/                  React + React Flow + Vite; src/logic (pure, vitest), src/components
tests/               pytest; examples/ (flows + graphs) are used by tests and docs
docs/                MkDocs pages (docs/superpowers/ is excluded from the site)
```

## Invariants (checklist)

Source of truth: `docs/superpowers/specs/2026-11-30-vgraph-design.md` §4.2-4.5; the code wins on conflict.

- [ ] Wiring is by parameter name and type; annotations are mandatory.
- [ ] No shadowing: a name has at most one producer on any path to a consumer, except
      on mutually exclusive branch arms. The error suggests renaming outputs.
- [ ] The missing-input check reasons over branch-exit scenarios; a plain parallel join is fine.
- [ ] Join rule: a node is decided when all forward predecessors finished; if all are
      skipped it is skipped, otherwise the R1-R5 rules decide (it runs, or is skipped with
      `upstream failed: X` or `missing input: p`), so a node with no ok predecessor can run
      by handling a failure. Back edges are never waited on.
- [ ] Skip reasons: `branch not taken (x=MEMBER)`, `upstream failed: X`, `missing input: p`,
      `stopped by user`, `all predecessors skipped`. All-skipped predecessors give the branch
      reason only if every one is a not-taken branch exit, else `all predecessors skipped`.
      Never-started nodes get `stopped by user` after a Stop, else `all predecessors skipped`.
- [ ] Loops are do-while shaped: a back edge may only leave a `@branch` exit. Feedback
      between passes only via a parameter with a Python default. No iteration limit
      (Stop is the escape hatch). Every execution is recorded (`#1..#N`).
- [ ] Exceptions as values R1-R5: failed counts as finished; a node runs after a failed
      predecessor only if every output it reads accepts the exception and it reads at
      least one; only direct successors handle; a failing branch sends the error to all
      exits; run fails iff a failed node was unhandled. A node skipped because a binding
      resolved to a failure from a non-direct predecessor fails the run even if another
      node handled it. `-> None` nodes cannot be handled. `BaseException` is not captured.
- [ ] No fail-fast; Stop skips unstarted nodes, running ones finish.
- [ ] Run inputs: YAML via `BaseLoader` + pydantic (`null`/`~` become `None` only for
      optional inputs); malformed YAML gives 422 with line/column.
- [ ] Server binds `127.0.0.1` only (no host option). Graph names match `^[A-Za-z0-9_-]+$`.
- [ ] Hot reload of `.py` is stale-bytecode safe and keeps the last good registry on
      import errors; graph YAML reloads too. UI saves rewrite YAML canonically
      (comments are lost). History: last 20 runs per graph, in memory; `repr` limit 4096.
- [ ] Public API: `load(path, functions=...)`, `Graph.run()` / `await Graph.arun()`,
      `GraphValidationError`, `InputError`, `RunResult(run_id, status, outputs[node][name], executions)`.

## Git workflow

Branch -> tests first -> code -> PR -> green CI -> `gh pr merge --rebase --delete-branch`.
Never merge commits, never squash. Pull main before the next branch. One branch per major piece.

## Commit conventions

Conventional commits (`feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`; `!` for
breaking). release-please derives versions and the changelog from them.

## Release

1. Merging to main makes release-please open/update a release PR; rebase-merge it to tag
   and create the GitHub Release.
2. `release.yml` then builds the UI, runs `uv build`, checks the wheel contains
   `vgraph/static/index.html`, publishes to PyPI with Trusted Publishing (OIDC,
   environment `pypi`, no tokens) and deploys docs with `mkdocs gh-deploy` to `gh-pages`.
3. PRs opened by `GITHUB_TOKEN` do not trigger CI: before merging the release PR run
   `gh workflow run ci.yml --ref <release-please branch>` and wait for it to pass.
4. release-please bumps `pyproject.toml` but not `uv.lock`: on the release branch run
   `uv lock`, commit `chore: sync uv.lock version` and push before merging (CI uses
   `uv sync --frozen`, so a stale project version there does not fail the build).

One-time setup by the maintainer:

- Repo settings > Actions > General: allow GitHub Actions to create and approve pull requests.
- PyPI trusted publisher for project `vgraph`: owner `Lorenzo-Gardini`, repository `vgraph`,
  workflow `release.yml`, environment `pypi`.
- Repo settings > Pages: deploy from branch `gh-pages` (root), after the first docs deploy.
