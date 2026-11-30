import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

import vgraph
from vgraph.model import GraphFile, dump_graph_yaml, graph_json_schema, parse_graph_yaml

SPEC_EXAMPLE = """\
vgraph: 1                      # format version
nodes:
  read_input:
    fn: myflows.io:read_input
    next: [by_format]
  by_format:                   # @branch
    fn: myflows.parsers:by_format
    next: {CSV: parse_csv, JSON: parse_json}
  parse_csv:  {fn: myflows.parsers:parse_csv,  next: [merge]}
  parse_json: {fn: myflows.parsers:parse_json, next: [merge]}
  merge:      {fn: myflows.report:merge}      # no next -> terminal
"""

CANONICAL = """\
vgraph: 1
nodes:
  read_input:
    fn: myflows.io:read_input
    next: [by_format]
  by_format:
    fn: myflows.parsers:by_format
    next: {CSV: parse_csv, JSON: parse_json}
  parse_csv:
    fn: myflows.parsers:parse_csv
    next: [merge]
  parse_json:
    fn: myflows.parsers:parse_json
    next: [merge]
  merge: {fn: 'myflows.report:merge'}
"""


def test_canonical_dump():
    assert dump_graph_yaml(parse_graph_yaml(SPEC_EXAMPLE)) == CANONICAL


def test_round_trip():
    g = parse_graph_yaml(SPEC_EXAMPLE)
    assert parse_graph_yaml(dump_graph_yaml(g)) == g


def test_yaml_bool_like_keys_stay_strings():
    text = "vgraph: 1\nnodes:\n  a: {fn: m:f, next: {YES: a, NO: b, ON: c}}\n"
    g = parse_graph_yaml(text)
    assert list(g.nodes["a"].next) == ["YES", "NO", "ON"]
    assert parse_graph_yaml(dump_graph_yaml(g)) == g


def test_duplicate_keys_rejected():
    text = "vgraph: 1\nnodes:\n  a: {fn: m:f}\n  a: {fn: m:g}\n"
    with pytest.raises(yaml.YAMLError, match="duplicate key 'a'"):
        parse_graph_yaml(text)


def test_unknown_key_rejected():
    with pytest.raises(ValidationError):
        parse_graph_yaml("vgraph: 1\nnodes: {}\nfoo: 1\n")
    with pytest.raises(ValidationError):
        parse_graph_yaml("vgraph: 1\nnodes:\n  a: {fn: m:f, foo: 1}\n")


def test_unsupported_version():
    with pytest.raises(ValidationError, match="unsupported format version"):
        parse_graph_yaml("vgraph: 2\nnodes: {}\n")


def test_schema_file_in_sync():
    path = Path(vgraph.__file__).parent / "graph.schema.json"
    assert json.loads(path.read_text()) == graph_json_schema()


def test_model_equality():
    assert GraphFile(vgraph=1, nodes={}) == GraphFile(vgraph=1, nodes={})
