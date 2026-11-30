from pathlib import Path

import pytest

from vgraph.inputs import InputError, coerce_inputs, input_skeleton, parse_inputs
from vgraph.registry import node

YAML = "vgraph: 1\nnodes:\n  a:\n    fn: load\n"


@node
def load(path: Path, sep: str = ",", flag: bool = False, ns: list[int] | None = None) -> int:
    return 0


@node
def plain(sep: str = ",") -> int:
    return 0


@pytest.fixture
def cg(compile_yaml):
    g, issues = compile_yaml(YAML, load)
    assert g is not None, issues
    return g


def test_skeleton(cg):
    assert input_skeleton(cg) == (
        "path:  # Path (required)\nsep: ','  # str\nflag: false  # bool\n"
        "ns: null  # list[int] | None\n"
    )


def test_parse_defaults_and_coercion(cg):
    assert parse_inputs(cg, "path: data.csv") == {
        "path": Path("data.csv"),
        "sep": ",",
        "flag": False,
        "ns": None,
    }
    assert parse_inputs(cg, "path: a\nflag: no\nsep: no\nns: [1, 2]") == {
        "path": Path("a"),
        "sep": "no",
        "flag": False,
        "ns": [1, 2],
    }


@pytest.mark.parametrize(
    ("text", "errors"),
    [
        ("sep: ';'", ["path: required"]),
        ("path:", ["path: required"]),
        ("path: a\nbogus: 1", ["bogus: unknown input"]),
        ("- a", ["inputs must be a mapping"]),
        (
            "path: a\npath: b",
            ["inputs are not valid YAML: found duplicate key 'path' (line 2, column 1)"],
        ),
        ("\x07", ["inputs are not valid YAML: special characters are not allowed"]),
        (
            "path: [1, 2",
            [
                "inputs are not valid YAML: expected ',' or ']', but got '<stream end>'"
                " (line 1, column 12)"
            ],
        ),
    ],
)
def test_errors(cg, text, errors):
    with pytest.raises(InputError) as e:
        parse_inputs(cg, text)
    assert e.value.errors == errors


def test_all_errors_collected_in_order(cg):
    with pytest.raises(InputError) as e:
        parse_inputs(cg, "x: 1\nflag: maybe\nns: [a]")
    assert [m.split(":")[0] for m in e.value.errors] == ["path", "flag", "ns", "x"]
    assert e.value.errors[0] == "path: required"
    assert e.value.errors[1].startswith("flag: ")


def test_empty_document(compile_yaml):
    g, _ = compile_yaml(YAML.replace("load", "plain"), plain)
    assert g is not None
    assert parse_inputs(g, "") == {"sep": ","}


def test_coerce_python_values(cg):
    assert coerce_inputs(cg, {"path": "x"})["path"] == Path("x")
    with pytest.raises(InputError):
        coerce_inputs(cg, {"path": "x", "nope": 1})


def test_unedited_skeleton_parses(cg):
    got = parse_inputs(cg, input_skeleton(cg).replace("path:", "path: data.csv", 1))
    assert got == {"path": Path("data.csv"), "sep": ",", "flag": False, "ns": None}


def test_null_only_for_optional_hints(cg):
    assert parse_inputs(cg, "path: a\nns: ~")["ns"] is None
    assert parse_inputs(cg, "path: a\nsep: null")["sep"] == "null"
