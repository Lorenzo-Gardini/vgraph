"""JSON-serializable views consumed by the UI."""

from __future__ import annotations

from typing import Any

from vgraph.compile import Issue
from vgraph.engine import Execution
from vgraph.inputs import type_name
from vgraph.registry import FunctionSpec, Param


def _safe_str(e: BaseException) -> str:
    try:
        return str(e)
    except Exception:
        return f"<unprintable {type(e).__name__}>"


def _bounded(text: str, limit: int | None) -> str:
    return text if limit is None else text[:limit]


def safe_repr(value: Any, limit: int | None = 4096) -> tuple[str, bool]:
    """Return (repr text, truncated); never raises."""
    try:
        text = repr(value)
    except Exception as e:
        return _bounded(f"<repr failed: {type(e).__name__}: {_safe_str(e)}>", limit), False
    if limit is not None and len(text) > limit:
        return text[:limit], True
    return text, False


def _values(d: dict[str, Any], limit: int | None) -> dict[str, dict[str, Any]]:
    return {
        k: dict(zip(("repr", "truncated"), safe_repr(v, limit), strict=True)) for k, v in d.items()
    }


def execution_view(e: Execution, full: bool = False) -> dict[str, Any]:
    limit = None if full else 4096
    return {
        "node": e.node,
        "number": e.number,
        "status": e.status.value,
        "inputs": _values(e.inputs, limit),
        "outputs": _values(e.outputs, limit),
        "error": None
        if e.error is None
        else _bounded(f"{type(e.error).__name__}: {_safe_str(e.error)}", limit),
        "traceback": e.traceback,
        "skip_reason": e.skip_reason,
        "branch_exit": e.branch_exit,
        "started_at": e.started_at.isoformat() if e.started_at else None,
        "ended_at": e.ended_at.isoformat() if e.ended_at else None,
    }


def _param_view(p: Param) -> dict[str, Any]:
    t = " | ".join([type_name(p.hint), *(c.__name__ for c in p.accepts)])
    return {
        "name": p.name,
        "type": t,
        "required": not p.has_default,
        "default": safe_repr(p.default)[0] if p.has_default else None,
        "accepts": [c.__name__ for c in p.accepts],
    }


def function_view(spec: FunctionSpec) -> dict[str, Any]:
    return {
        "ref": spec.ref,
        "module": spec.fn.__module__,
        "name": spec.fn.__name__,
        "kind": spec.kind,
        "params": [_param_view(p) for p in spec.params],
        "outputs": [{"name": n, "type": type_name(h)} for n, h in spec.outputs.items()],
        "members": list(spec.members),
    }


def issue_view(i: Issue) -> dict[str, Any]:
    return {
        "code": i.code,
        "message": i.message,
        "node": i.node,
        "edge": list(i.edge) if i.edge else None,
    }
