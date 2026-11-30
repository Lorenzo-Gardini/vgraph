import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import NamedTuple

import pytest
from pydantic import BaseModel

from vgraph.registry import ImportIssue, Registry, branch, discover, node, ref_of


class CsvError(Exception): ...


class Fmt(Enum):
    CSV = "csv"
    JSON = "json"


@dataclass
class Parsed:
    table: list[int]
    n_rows: int


class Named(NamedTuple):
    table: list[int]
    n_rows: int


class Model(BaseModel):
    table: list[int]
    n_rows: int


def test_missing_annotations():
    with pytest.raises(TypeError, match="f: parameter 'x' has no type annotation"):

        @node
        def f(x): ...

    with pytest.raises(TypeError, match="f: variadic parameters are not supported"):

        @node
        def f(*args: int) -> int: ...


def test_missing_return_message():
    def f(x: int): ...

    with pytest.raises(TypeError, match="f: missing return annotation"):
        node(f)


@pytest.mark.parametrize("cls", [Parsed, Named, Model])
def test_struct_outputs(cls):
    @node
    def parse() -> cls: ...

    assert Registry.of(parse).functions[ref_of(parse)].outputs == {
        "table": list[int],
        "n_rows": int,
    }


def test_single_and_none_outputs():
    @node
    def load_config() -> dict: ...

    @node(out="table")
    def parse_json() -> list[int]: ...

    @node
    def side() -> None: ...

    reg = Registry.of(load_config, parse_json, side)
    assert reg.functions[ref_of(load_config)].outputs == {"load_config": dict}
    assert reg.functions[ref_of(parse_json)].outputs == {"table": list[int]}
    assert reg.functions[ref_of(side)].outputs == {}


def test_branch():
    @branch
    def by_format(path: Path) -> Fmt: ...

    spec = Registry.of(by_format).functions[ref_of(by_format)]
    assert spec.members == ("CSV", "JSON")
    assert spec.outputs == {"by_format": Fmt}

    @branch
    def bad(path: Path) -> str: ...

    bad.__name__ = "by_format"
    with pytest.raises(TypeError, match="by_format: @branch must return an Enum"):
        Registry.of(bad)


def test_accepts_and_callable():
    @node
    async def merge(table: list[int] | CsvError, k: int = 2) -> int:
        return 1

    spec = Registry.of(merge).functions[ref_of(merge)]
    assert spec.params[0].accepts == (CsvError,)
    assert spec.params[1].has_default
    assert spec.is_async

    @node
    def add(a: int) -> int:
        return a + 1

    assert add(1) == 2


@pytest.fixture
def clean_imports():
    path, mods = list(sys.path), set(sys.modules)
    yield
    sys.path[:] = path
    for m in set(sys.modules) - mods:
        del sys.modules[m]


def test_discover_directory(tmp_path, clean_imports):
    pre = "from vgraph.registry import node, branch\nfrom enum import Enum\n"
    (tmp_path / "a.py").write_text(pre + "@node\ndef fa() -> int: ...\n")
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "b.py").write_text(pre + "class E(Enum):\n    X = 1\n@branch\ndef fb() -> E: ...\n")
    (pkg / "__init__.py").write_text("from pkg.b import fb\n")
    (tmp_path / "broken.py").write_text("def (:\n")

    reg = discover(tmp_path)
    assert sorted(reg.functions) == ["a:fa", "pkg.b:fb"]
    assert len(reg.issues) == 1
    assert reg.issues[0].module == "broken"
    assert "SyntaxError" in reg.issues[0].message
    assert reg.issues[0] == ImportIssue("broken", reg.issues[0].message)


def test_discover_module_name(tmp_path, clean_imports):
    pkg = tmp_path / "vg_pkg_x"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    (pkg / "m.py").write_text("from vgraph.registry import node\n@node\ndef g() -> int: ...\n")
    sys.path.insert(0, str(tmp_path))
    assert list(discover("vg_pkg_x").functions) == ["vg_pkg_x.m:g"]


def test_discover_broken_module_name_reports_once(tmp_path, clean_imports):
    (tmp_path / "vg_broken_x.py").write_text("def (:\n")
    sys.path.insert(0, str(tmp_path))
    reg = discover("vg_broken_x")
    assert len(reg.issues) == 1
    assert reg.issues[0].module == "vg_broken_x"
