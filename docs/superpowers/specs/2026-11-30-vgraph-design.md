# vgraph — design

Date: 2026-11-30 · Status: draft for approval

## 1. Intent

`vgraph` is a Python library (>= 3.12) plus a local web UI for composing plain,
typed Python functions into an executable graph, in the spirit of AWS Step
Functions, and watching it run.

It is a **personal, local developer tool**: one developer writes small functions,
composes them in the browser (or in YAML), runs the graph on their own machine and
inspects every node's inputs, outputs and errors. The two driving goals are:

1. **The developer writes as little code as possible** — no wiring of parameter
   names, no state dictionaries, no condition strings.
2. **As few mistakes as possible slip through** — typos, missing inputs, unhandled
   branch values and ambiguous data are caught when the graph is loaded/edited,
   not halfway through a run.

### Goals
- Register functions with a decorator; build graphs from them in a visual editor.
- Branches (choices), fan-out/join (barriers), loops, error handling as data.
- Live execution view with AWS-like colours; per-node inspection of every execution.
- Graphs stored as clean, hand-editable, diff-friendly YAML; runnable from Python.
- Installable from PyPI with automated releases and published docs.

### Non-goals (v1)
- Multi-user, remote, hosted or shared server; authentication.
- Retries and timeouts per node (developer fixes and re-runs; may later become
  `@node(retries=…)`).
- Map/foreach over lists (AWS Map state). Most likely next feature.
- Constant per-node parameters in YAML (`sep: ";"`).
- A Python builder API for graphs (graphs are YAML or UI; Python only loads/runs).
- A CLI `run` command (`graph.run()` from Python covers scripting).
- Persisting run history to disk.
- Multiprocessing / CPU parallelism.
- Manual node positioning.

### Anti-goals (would be a failure even if it "works")
- Stringly-typed wiring where a typo only shows up at run time.
- A global mutable state bag visible to every function.
- Silent "last writer wins" merging of values.
- A server reachable from the network (it executes arbitrary local code).

## 2. Constraints

- Python >= 3.12, managed with **uv**; build backend `uv_build`.
- License **Apache-2.0** (already in the repo).
- Repo: `github.com/Lorenzo-Gardini/vgraph`; PyPI project `vgraph` already created.
- Everything user-facing in **English** (code, docstrings, errors, README, docs,
  AGENTS.md, commit messages).
- Independent from the author's earlier `lightweight-dag` library; reuse its
  conventions (uv_build, pytest-cov config, README style, `Success/Error/Skipped`
  result typing) but not its engine (it resolves inputs by node id, has no typed
  branches, no exceptions-as-values, no async).

## 3. Approaches considered

### Data flow between nodes (the central choice)
| Approach | Trade-off |
|---|---|
| A. Global state bag (AWS style): every node receives/merges a dict | Easy to debug, but functions see everything and keys are strings → typos fail at run time. |
| B. Explicit per-parameter wiring in the UI | Unambiguous, but noisy; joins after branches need N wires per parameter. |
| **C. Resolution by name + type from the function signature (chosen)** | Zero wiring, statically validatable. The engine still keeps every result for inspection, but each function only receives the parameters it declares. |

### Branch decision
Edge condition strings (AWS Choice) — rejected, stringly-typed. Per-node boolean
guards — rejected, hard to read from the drawing. **Chosen:** a branch is a
function returning an `Enum`; one exit per member.

### Error handling
Separate "on error" port (AWS Catch) — rejected, needs dedicated handler nodes and
manual wiring. **Chosen:** the exception replaces the failed node's outputs and
flows along the same edges; a consumer receives it only if it declares it in its
parameter type.

### Execution
Sequential — rejected, parallel branches would be fake. Multiprocessing —
rejected, forces pickling. **Chosen:** asyncio + thread pool.

### UI stack
Pure-Python UI (NiceGUI/Streamlit) — no decent graph editor, poor live updates.
LiteGraph/Drawflow — wrong look (port/wire style). **Chosen:** React + React Flow
(xyflow), built with Vite, served by FastAPI with a WebSocket for live state.

### Loops
Map/foreach only — doesn't cover "repeat until valid". **Chosen:** real cycles,
allowed only through back edges leaving a `@branch` exit (Step Functions style).

### Relationship to lightweight-dag
Depend on it / evolve it — rejected, almost every rule here conflicts with its
model and it is already published at 0.4.0. **Chosen:** independent.

### Docs
GitHub Wiki — outside PRs/CI, no API generation. **Chosen:** MkDocs Material +
mkdocstrings on GitHub Pages.

## 4. Decided design

### 4.1 Registering functions

```python
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from vgraph import node, branch

class Fmt(Enum):
    CSV = "csv"
    JSON = "json"

@dataclass
class Parsed:
    table: Table
    n_rows: int

@branch
def by_format(path: Path) -> Fmt:
    return Fmt(path.suffix[1:])          # unknown suffix -> ValueError -> red node

@node
def parse_csv(path: Path) -> Parsed: ...          # outputs: table, n_rows

@node(out="table")
def parse_json(path: Path) -> Table: ...          # outputs: table

@node
def merge(table: Table | CsvError) -> Report: ... # outputs: merge
```

- Only functions decorated with `@node` / `@branch` are registered.
- `sync def` and `async def` are both supported.
- **Annotations are mandatory** for every parameter and the return. Missing ones
  raise at import time (decoration time) with a message pointing at the function.
- **Outputs**:
  - return type is a `dataclass`, `NamedTuple` or pydantic `BaseModel` → each
    field is a named output;
  - any other type → one output named after the function, or `out="…"`;
  - `None` → no outputs (side-effect node).
- **Branch**: return type must be an `Enum` subclass. The returned member selects
  the exit; the value is also exposed as an output named after the function.
- A function's registry identity is `"package.module:function"`.

### 4.2 Input resolution
- A node parameter named `x` of type `T` is fed by the value named `x` produced
  by its upstream producer (an ancestor along forward edges, see loops).
- **No shadowing:** on any forward path to a consumer a name has **at most one
  producer**. The only exception is producers on mutually exclusive arms of a
  branch (only one can run). A chain `load -> table`, `drop_nulls(table) -> table`
  is a validation error; the fix (suggested in the error message) is to rename the
  output, e.g. `drop_nulls(table) -> clean_table`. Consequence: reusing the same
  function twice is only valid on mutually exclusive arms
  (`shortcut:` upgrade path is a per-node output alias in YAML, e.g.
  `out: {table: table_b}`).
- Python **defaults** are used when no upstream produces the name.
- Parameters produced by no upstream and without a default are **graph inputs**
  (inferred). Graph **outputs** are the outputs of terminal nodes (no `next`),
  keyed by node id: `result.outputs["merge"]["report"]`.
- Type compatibility producer → consumer is checked statically (best effort:
  `issubclass`/union membership/generics origin; `Any` matches everything).

### 4.3 Branches, joins, fan-out (one rule for all nodes)
- A node with several normal outgoing edges starts all successors **in parallel**.
- A node **runs** when all its forward predecessors are *ok* or *skipped* and at
  least one is *ok* (or it is an entry node).
- If all forward predecessors are *skipped*, the node is **skipped** (propagates).
- Exits of a branch not taken are **skipped** (reason: "branch not taken
  (by_format=JSON)").
- There is no special barrier node type: the join rule *is* the barrier.
- **Ambiguity is an error:** if two producers of the same name both reach a
  consumer and are not on mutually exclusive branch arms — whether they are in
  parallel or one after the other (see "no shadowing" in §4.2) — validation fails
  with a message naming both producers. The same name produced on mutually
  exclusive branch arms is normal and intended.

### 4.4 Exceptions as values
A node raising an exception becomes **failed** (red); the traceback is kept and
each of its outputs is replaced by the exception. Handling is **local and
explicit**:

- **R1.** A failed predecessor counts as *finished* for the join rule (like ok).
- **R2.** A node `N` with a failed forward predecessor `P` **runs only if** it
  reads at least one output of `P` **and** every output of `P` it reads is
  annotated to accept that exception (`isinstance` against the exception classes
  in the annotation, e.g. `Table | CsvError`, `Table | Exception`). Otherwise `N`
  is skipped with reason "upstream failed: P". So an ordering-only edge (reads
  nothing from `P`) is skipped, and a node accepting the exception for `table`
  but requiring `n_rows: int` is skipped.
- **R3.** Only **direct successors** of `P` can handle its failure. A node skipped
  for "upstream failed" does not carry the exception further; its descendants
  skip by normal propagation.
- **R4.** A failing `@branch` sends the exception to **all** its exits through
  its output named after the function (an exit declares e.g.
  `by_format: Fmt | ValueError`). A `-> None` node has no outputs, so its failure
  **cannot be handled** (return something to make it handleable).
- **R5.** The **run fails** iff at least one failed node was not handled by any
  direct successor (a failed terminal node counts as unhandled). Otherwise the
  run is ok even if some nodes are red.
- `BaseException` subclasses that are not `Exception` (`KeyboardInterrupt`,
  `SystemExit`, `CancelledError`) are never captured.
- Which exceptions a function raises can't be known statically; the UI shows a
  badge on nodes that declare handling ("handles CsvError").

### 4.5 Loops
1. A **back edge** is an edge that closes a cycle (computed, not declared:
   DFS from entry nodes in a deterministic order). Rendered dashed; ignored for
   layout ranking.
2. A back edge may only leave a **`@branch` exit**. A cycle without a branch is a
   validation error.
3. Taking a back edge to node `T` starts a new **iteration**: wait for in-flight
   nodes forward-reachable from `T` to finish, reset all nodes forward-reachable
   from `T` to *pending*, then start `T`.
4. The join rule considers **forward edges only**; back edges re-activate, they
   are never waited on.
5. Static validation (inputs resolvable, conflicts, no shadowing) runs on the
   forward-edge graph. **Feedback between passes:** a parameter may also be fed
   by a producer inside the loop that comes *after* it (reachable only through
   the back edge) **only if the parameter has a Python default**. Pass 1 uses the
   default; pass N ≥ 2 receives the value from the previous pass. Example:
   `generate(feedback: str = "")` ← `validate -> feedback` ← branch back to
   `generate`. Without a default this is a validation error.
   When a pass starts, reset nodes turn pending but **their last values stay
   available** until overwritten; nodes always receive the most recent value.
6. **Every execution of a node is recorded** (`#1…#N`): status, inputs, outputs,
   error/traceback, skip reason, start/end time. The node box shows a `×N` badge
   and the colour of its latest execution.
7. **No iteration limit**; the user stops runaway loops with Stop. Leave a
   `shortcut:` comment; upgrade path is `max_iterations` in YAML.

### 4.6 Execution engine
- asyncio event loop; sync functions run in a thread pool executor, async ones
  are awaited directly.
- **No fail-fast**: independent branches keep running after a failure.
- **Stop** (from UI or API): nodes not started become skipped ("stopped by
  user"); running nodes finish (threads can't be killed); run status "stopped".
- Every run has a `run_id` (UUID4).
- Python API:
  ```python
  from vgraph import load
  result = load("graphs/ingest.yaml", functions="myflows").run(path="data.csv")
  result.run_id, result.status, result.outputs, result.executions["parse_csv"]
  ```
  Inputs to `run()` go through the same pydantic validation as the UI.
- The engine emits events (run started/finished, node state changed with
  execution number) consumed by the server and available to Python callers.

### 4.7 Graph file format (YAML)

```yaml
vgraph: 1                      # format version
nodes:
  read_input:
    fn: myflows.io:read_input
    next: [by_format]
  by_format:                   # @branch: next is a map Enum member name -> node id
    fn: myflows.parsers:by_format
    next: {CSV: parse_csv, JSON: parse_json}
  parse_csv:  {fn: myflows.parsers:parse_csv,  next: [merge]}
  parse_json: {fn: myflows.parsers:parse_json, next: [merge]}
  merge:      {fn: myflows.report:merge}      # no next -> terminal
```

- Keys of `nodes` are node ids (default = function name; `_2`, `_3` on reuse).
- `next` is a list for `@node`, a map (Enum member **name** → node id) for
  `@branch`; several members may point to the same node. **Every member must be
  mapped** (no default exit).
- No positions, no constants, no layout data.
- Saving from the UI **rewrites the file canonically** (deterministic key order,
  clean diffs) from the pydantic model with PyYAML; hand-written comments are
  not preserved on UI saves.
- Schema defined as pydantic models; a **JSON Schema** is exported (and shipped)
  for editor autocompletion.
- Validation on load and live in the UI: unknown `fn`, unknown ids in `next`,
  branch coverage, back edges only from branches, inputs resolvable on every
  forward path, type compatibility, parallel name conflicts, annotation errors
  surfaced from the registry. Errors carry a location (node id / edge) so the UI
  can highlight them.

### 4.8 Server and CLI
- `vgraph serve <module-or-package | directory> [--graphs ./graphs] [--port N]`
  - a module/package is imported; a directory is imported recursively.
  - binds **127.0.0.1 only** (no option to bind other interfaces in v1).
  - opens the browser.
- **Hot reload** (watchfiles): on `.py` change re-import modules, rebuild registry,
  re-validate open graphs, push updated palette/errors to the UI; on `.yaml`
  change in the graphs folder, reload the graph. Hot reload does not restart the
  server, so in-memory run history survives.
- **Run history** in memory: last 20 runs per graph.
- FastAPI REST for graphs/registry/validation + one WebSocket for live run events.

### 4.9 UI
- React + React Flow (xyflow) + TypeScript (strict) + Vite; layout via `dagre`,
  top-to-bottom; built assets are shipped inside the Python wheel (users never
  need Node).
- **Palette**: registered functions grouped by module, searchable, showing
  signature summary (`path → table, n_rows`, branch members). Drag onto canvas.
- **Canvas**: drag to connect; branch nodes expose one handle per Enum member;
  back edges dashed; live validation with red badges and a clickable error list.
- **Graphs**: list `*.yaml` in the graphs folder; new / open / save / duplicate /
  delete. Saving an invalid graph is allowed; **Run is disabled** while invalid.
- **Run dialog**: YAML editor pre-filled with a skeleton of the inferred inputs
  (keys + defaults); parsed with `yaml.BaseLoader` (all strings, avoids the
  `no → False` trap) and coerced/validated by pydantic `TypeAdapter`s from the
  declared types; errors shown inline; Run disabled until valid; "last inputs"
  remembered per graph. JSON paste also accepted.
- **Colours** (AWS-like):
  | State | Colour |
  |---|---|
  | pending | light grey |
  | running | blue |
  | ok | green |
  | failed | red |
  | skipped | dark grey |
- **Node panel** (click a node): status, duration, inputs, outputs (`repr()`
  truncated to a few KB with "show all"), error + collapsible traceback, skip
  reason, and an **execution selector `#1…#N`** for nodes run several times.
- **Run history**: dropdown of recent runs (run_id, time, status) to replay their
  colours and values.
- Stop button during a run.

### 4.10 Repository, quality, release
- Layout: `src/vgraph/` (library + server + built static UI), `ui/` (frontend
  sources), `tests/`, `examples/` (tracked example functions + graphs used by docs
  and tests), `docs/` (MkDocs), `graphs/` **git-ignored**.
- Python: `ruff` (lint+format), `pyright` (standard), `pytest` + `pytest-asyncio`
  + `pytest-cov`. Frontend: TS strict, `vitest` for pure logic only. No e2e tests;
  engine, validation and the WebSocket protocol are tested in Python (FastAPI
  `TestClient`).
- **CI** (`ci.yml`, on PRs and main): Python 3.12 / 3.13 / 3.14 matrix, frontend
  typecheck + build + vitest, `mkdocs build --strict`.
- **Release**: conventional commits; **release-please** opens a release PR on
  main; merging it tags + creates a GitHub Release; `release.yml` builds the
  frontend, `uv build`, publishes to PyPI via **Trusted Publishing** (OIDC,
  environment `pypi`, no tokens) and deploys docs to GitHub Pages. Initial
  version `0.1.0`.
- **Docs** (MkDocs Material + mkdocstrings): Getting started · Concepts (nodes,
  branches, join rule, exceptions as values, loops, inputs/outputs) · YAML format
  · UI · API reference (generated) · Contributing. `docs/superpowers/` excluded
  from the site.
- **README**: HTML-centred header with badges in the style of the author's
  `lightweight-dag`, an animated **GIF of a live run** (graph turning blue →
  green/red/grey), screenshots of the node panel and editor, code examples.
  Media generated by a Playwright script (dev-only tool, not a test).
- **AGENTS.md**: everything an agent needs — commands (uv, npm, tests, docs),
  architecture map, the rules in §4.2–4.5 as invariants, git workflow, commit
  conventions, release process.
- **Git workflow**: feature branch → tests first → code → PR when CI is green →
  **rebase merge only** (never merge commits or squash) → pull main → next
  branch. One branch per major piece (design, scaffolding/CI/release, engine,
  validation/YAML, server, UI, docs/README/media).

## 5. Left to the builder
- Exact WebSocket message schema and REST endpoints.
- Internal module layout of `src/vgraph/`.
- Type-compatibility algorithm details beyond §4.2 (document limits).
- The exact static analysis for "may run concurrently / not mutually exclusive"
  in §4.3, as long as it is conservative (never misses a real conflict) and
  explained in docs.
- Visual polish of the UI within the colour scheme above.
- How the built UI is included in the wheel. Note: the repo `.gitignore` (GitHub
  Python template) ignores `dist/` and `lib/` anywhere, which can hide frontend
  folders and build output — adjust it and verify the wheel contains the assets.
