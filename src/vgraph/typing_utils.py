"""Type-annotation helpers: output fields, exception unions, compatibility."""

from __future__ import annotations

import dataclasses
import types
from functools import reduce
from operator import or_
from typing import Any, Union, get_origin, get_type_hints

from pydantic import BaseModel

_UNIONS = (Union, types.UnionType)


def _members(hint: Any) -> tuple[Any, ...]:
    from typing import get_args

    return get_args(hint) if get_origin(hint) in _UNIONS else (hint,)


def _is_exc(t: Any) -> bool:
    return isinstance(t, type) and issubclass(t, Exception)


def exception_classes(hint: Any) -> tuple[type[Exception], ...]:
    """Exception subclasses appearing in a (union) hint."""
    return tuple(t for t in _members(hint) if _is_exc(t))


def value_hint(hint: Any) -> Any:
    """The hint minus exception classes (``None`` if nothing is left)."""
    rest = tuple(t for t in _members(hint) if not _is_exc(t))
    if not rest:
        return None
    return reduce(or_, rest)


def _struct_fields(t: Any) -> dict[str, Any] | None:
    """Field hints for a dataclass, NamedTuple or pydantic model, else None."""
    if not isinstance(t, type):
        return None
    if issubclass(t, BaseModel):
        return {k: f.annotation for k, f in t.model_fields.items()}
    if dataclasses.is_dataclass(t) or (issubclass(t, tuple) and hasattr(t, "_fields")):
        hints = get_type_hints(t)
        names = (
            [f.name for f in dataclasses.fields(t)]
            if dataclasses.is_dataclass(t)
            else list(t.__annotations__)
        )
        return {n: hints[n] for n in names}
    return None


def output_fields(return_hint: Any, fn_name: str, out: str | None) -> dict[str, Any]:
    """Named outputs produced by a function with this return hint."""
    v = value_hint(return_hint)
    if v is None or v is type(None):
        return {}
    return _struct_fields(v) or {out or fn_name: v}


def extract_outputs(return_hint: Any, fields: dict[str, Any], value: Any) -> dict[str, Any]:
    """Map a returned value onto the named outputs in ``fields``."""
    if not fields:
        return {}
    if _struct_fields(value_hint(return_hint)) is not None:
        return {k: getattr(value, k) for k in fields}
    return {next(iter(fields)): value}


def is_compatible(produced: Any, consumed: Any) -> bool:
    """Best effort: generic arguments are not compared, only their origins."""
    if produced is Any or consumed is Any:
        return True
    cons = _members(consumed)
    return all(any(_one(p, c) for c in cons) for p in _members(produced))


def _one(p: Any, c: Any) -> bool:
    if p is Any or c is Any:
        return True
    p, c = get_origin(p) or p, get_origin(c) or c
    try:
        return issubclass(p, c)
    except TypeError:
        return p == c
