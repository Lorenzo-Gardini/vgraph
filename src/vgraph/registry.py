"""``@node`` / ``@branch`` decorators, function specs and discovery."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Literal, get_type_hints

from vgraph.typing_utils import exception_classes, output_fields, value_hint


def _check(fn: Callable[..., Any]) -> None:
    sig = inspect.signature(fn)
    name = fn.__name__
    for p in sig.parameters.values():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            raise TypeError(f"{name}: variadic parameters are not supported")
        if p.annotation is p.empty:
            raise TypeError(f"{name}: parameter '{p.name}' has no type annotation")
    if sig.return_annotation is sig.empty:
        raise TypeError(f"{name}: missing return annotation")


def _mark(fn: Callable[..., Any], kind: str, out: str | None) -> Callable[..., Any]:
    _check(fn)
    fn.__vgraph__ = (kind, out)  # type: ignore[attr-defined]
    return fn


def node(fn: Callable[..., Any] | None = None, *, out: str | None = None) -> Any:
    """Register a function as a graph node (use ``out=`` to name its single output)."""
    if fn is None:
        return lambda f: _mark(f, "node", out)
    return _mark(fn, "node", out)


def branch(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Register a function returning an Enum as a branch."""
    return _mark(fn, "branch", None)


@dataclass(frozen=True)
class Param:
    name: str
    hint: Any
    has_default: bool
    default: Any
    accepts: tuple[type[Exception], ...]


@dataclass(frozen=True)
class FunctionSpec:
    ref: str
    fn: Callable[..., Any]
    kind: Literal["node", "branch"]
    params: tuple[Param, ...]
    outputs: dict[str, Any]
    return_hint: Any
    enum: type[Enum] | None
    is_async: bool

    @property
    def members(self) -> tuple[str, ...]:
        return tuple(m.name for m in self.enum) if self.enum else ()


@dataclass(frozen=True)
class ImportIssue:
    module: str
    message: str


def ref_of(fn: Callable[..., Any]) -> str:
    return f"{fn.__module__}:{fn.__qualname__}"


def _spec(fn: Callable[..., Any]) -> FunctionSpec:
    kind, out = fn.__vgraph__  # type: ignore[attr-defined]
    hints = get_type_hints(fn)
    ret = hints["return"]
    params = tuple(
        Param(
            p.name,
            value_hint(hints[p.name]),
            p.default is not p.empty,
            None if p.default is p.empty else p.default,
            exception_classes(hints[p.name]),
        )
        for p in inspect.signature(fn).parameters.values()
    )
    enum = None
    if kind == "branch":
        enum = value_hint(ret)
        if not (isinstance(enum, type) and issubclass(enum, Enum)):
            raise TypeError(f"{fn.__name__}: @branch must return an Enum")
        outputs: dict[str, Any] = {fn.__name__: enum}
    else:
        outputs = output_fields(ret, fn.__name__, out)
    return FunctionSpec(
        ref_of(fn), fn, kind, params, outputs, ret, enum, inspect.iscoroutinefunction(fn)
    )


@dataclass
class Registry:
    functions: dict[str, FunctionSpec] = field(default_factory=dict)
    issues: list[ImportIssue] = field(default_factory=list)

    @classmethod
    def of(cls, *fns: Callable[..., Any]) -> Registry:
        reg = cls()
        for fn in fns:
            spec = _spec(fn)
            reg.functions[spec.ref] = spec
        return reg


def _import(name: str, reg: Registry) -> Any:
    try:
        return importlib.import_module(name)
    except (Exception, SystemExit) as e:  # noqa: BLE001 - any import failure becomes an issue
        reg.issues.append(ImportIssue(name, f"{type(e).__name__}: {e}"))
        return None


def _collect(mod: Any, reg: Registry) -> None:
    for obj in vars(mod).values():
        if callable(obj) and hasattr(obj, "__vgraph__") and obj.__module__ == mod.__name__:
            try:
                spec = _spec(obj)
            except Exception as e:  # noqa: BLE001
                reg.issues.append(ImportIssue(mod.__name__, f"{type(e).__name__}: {e}"))
                continue
            reg.functions[spec.ref] = spec


def is_user_code(rel: Path) -> bool:
    """False for a path (relative to a directory target) in a cache, hidden dir or venv."""
    return not any(p.startswith(("__pycache__", ".")) or p == "site-packages" for p in rel.parts)


def discover(target: str | Path) -> Registry:
    """Import a module/package name or a directory and register its functions."""
    reg = Registry()
    path = Path(target)
    if isinstance(target, Path) or path.is_dir():
        root, prefix = path.resolve(), ""
        if (root / "__init__.py").exists():  # a package dir: import it by name
            root, prefix = root.parent, root.name + "."
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        names = []
        for py in sorted(path.resolve().rglob("*.py")):
            rel = py.relative_to(path.resolve()).with_suffix("")
            if not is_user_code(rel):
                continue
            parts = rel.parts[:-1] if rel.name == "__init__" else rel.parts
            if parts:
                names.append(prefix + ".".join(parts))
        if prefix:
            names.insert(0, prefix.rstrip("."))
    else:
        top = _import(str(target), reg)
        if top is None:  # already recorded as an issue
            return reg
        names = [str(target)]
        if hasattr(top, "__path__"):
            names += [
                m.name
                for m in pkgutil.walk_packages(
                    top.__path__, f"{top.__name__}.", onerror=lambda _n: None
                )
            ]
    for name in dict.fromkeys(names):
        if (mod := _import(name, reg)) is not None:
            _collect(mod, reg)
    return reg
