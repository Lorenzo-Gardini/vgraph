# Loops

Cycles are real, but loops are do-while shaped: a **back edge** may only leave a
`@branch` exit, so put the branch at the end of the loop. A cycle without a branch is a
validation error. Back edges are computed, not declared, and drawn dashed in the UI.

`examples/graphs/retry.yaml`:

```yaml
vgraph: 1
nodes:
  download: {fn: "flows.retry:download", next: [evaluate]}
  evaluate: {fn: "flows.retry:evaluate", next: [check]}
  check:
    fn: flows.retry:check
    next: {RETRY: download, DONE: publish}
  publish: {fn: "flows.retry:publish"}
```

## Feedback between passes

A parameter can be fed by a producer later in the loop only if it has a Python default.
The first pass uses the default; later passes receive the value from the previous pass.

```python
@node
async def download(feedback: str = "") -> int:
    return len(feedback) + 1


@node(out="feedback")
async def evaluate(download: int) -> str:
    return "x" * download
```

Without a default this is a validation error.

A node in a loop can also read its own output from the previous pass, for example a counter:

```python
@node(out="attempt")
def attempt(attempt: int = 0) -> int:
    return attempt + 1
```

## Passes and executions

Taking a back edge to `T` waits for in-flight nodes reachable from `T`, resets them to
pending (their last values stay available until overwritten), then starts `T`. The join
rule looks at forward edges only. Every execution is recorded as `#1…#N`, and the node
shows a `×N` badge.

There is **no iteration limit**: use Stop to end a runaway loop.
