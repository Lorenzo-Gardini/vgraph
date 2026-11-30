"""Run inputs: YAML skeleton for the Run dialog, parsing and validation."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, get_args, get_origin

import yaml
from pydantic import TypeAdapter, ValidationError

from vgraph.compile import CompiledGraph
from vgraph.model import StrictLoader

_NULLS = ("null", "Null", "NULL", "~")


class InputError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def type_name(hint: Any) -> str:
    if isinstance(hint, type) and get_origin(hint) is None:
        return hint.__name__
    return re.sub(r"\b(?:\w+\.)+", "", str(hint))


def _dump(value: Any) -> str:
    return yaml.safe_dump(value, default_flow_style=True, width=10**9).split("\n...")[0].strip()


def input_skeleton(cg: CompiledGraph) -> str:
    lines = []
    for name, p in cg.inputs.items():
        t = type_name(p.hint)
        lines.append(
            f"{name}:  # {t} (required)"
            if not p.has_default
            else f"{name}: {_dump(p.default)}  # {t}"
        )
    return "".join(line + "\n" for line in lines)


def coerce_inputs(cg: CompiledGraph, values: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    errors: list[str] = []
    for name, p in cg.inputs.items():
        if name not in values or values[name] == "":  # "" = empty YAML scalar
            if p.has_default:
                out[name] = p.default
            else:
                errors.append(f"{name}: required")
            continue
        try:
            out[name] = TypeAdapter(p.hint).validate_python(values[name])
        except ValidationError as e:
            errors.extend(f"{name}: {err['msg']}" for err in e.errors())
    errors.extend(f"{k}: unknown input" for k in values if k not in cg.inputs)
    if errors:
        raise InputError(errors)
    return out


def parse_inputs(cg: CompiledGraph, text: str) -> dict[str, Any]:
    try:
        data = yaml.load(text, Loader=StrictLoader)  # noqa: S506 - yields only str/list/dict
    except yaml.YAMLError as e:  # ReaderError (control characters) has no mark or problem
        m = getattr(e, "problem_mark", None)
        at = f" (line {m.line + 1}, column {m.column + 1})" if m else ""
        problem = getattr(e, "problem", None) or getattr(e, "reason", None) or "syntax error"
        raise InputError([f"inputs are not valid YAML: {problem}{at}"]) from e
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise InputError(["inputs must be a mapping"])
    for k, v in data.items():
        hint = cg.inputs[k].hint if k in cg.inputs else None
        if v in _NULLS and (hint is type(None) or type(None) in get_args(hint)):
            data[k] = None  # YAML null only where the hint allows None; a str input keeps "null"
    return coerce_inputs(cg, data)
