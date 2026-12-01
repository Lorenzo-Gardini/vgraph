from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from vgraph.compile import compile_graph
from vgraph.model import parse_graph_yaml
from vgraph.registry import ImportIssue, Registry, branch, node, ref_of


class CsvError(Exception): ...


class Table: ...


class Report: ...


class Fmt(Enum):
    CSV = "csv"
    JSON = "json"


class Verdict(Enum):
    RETRY = "retry"
    OK = "ok"


@dataclass
class Parsed:
    table: Table
    n_rows: int


# Spec §4.1 / §4.7 example.
@node
def read_input(path: Path) -> None: ...


@branch
def by_format(path: Path) -> Fmt:
    return Fmt(path.suffix[1:])


@node
def parse_csv(path: Path) -> Parsed: ...


@node(out="table")
def parse_json(path: Path) -> Table: ...


@node
def merge(table: Table | CsvError) -> Report: ...


SPEC_FNS = (read_input, by_format, parse_csv, parse_json, merge)
SPEC_YAML = """
vgraph: 1
nodes:
  read_input: {fn: read_input, next: [by_format]}
  by_format: {fn: by_format, next: {CSV: parse_csv, JSON: parse_json}}
  parse_csv: {fn: parse_csv, next: [merge]}
  parse_json: {fn: parse_json, next: [merge]}
  merge: {fn: merge}
"""


def g(body: str) -> str:
    return "vgraph: 1\nnodes:\n" + "\n".join(f"  {line}" for line in body.strip().splitlines())


def codes(issues):
    return [i.code for i in issues]


def only(issues, code):
    assert codes(issues) == [code], issues
    return issues[0]


def test_spec_example_compiles(compile_yaml):
    compiled, issues = compile_yaml(SPEC_YAML, *SPEC_FNS)
    assert issues == []
    assert compiled is not None
    assert list(compiled.inputs) == ["path"]
    assert compiled.specs["merge"].ref == ref_of(merge)
    b = compiled.bindings["merge"]["table"]
    # same name on mutually exclusive arms is fine
    assert b.producers == ("parse_csv", "parse_json")
    assert b.feedback == () and not b.graph_input
    assert compiled.bindings["by_format"]["path"].graph_input


def test_unknown_function(compile_yaml):
    compiled, issues = compile_yaml(g("a: {fn: nope:ghost}"))
    assert compiled is None
    i = only(issues, "unknown_function")
    assert i.node == "a" and "nope:ghost" in i.message and "'a'" in i.message


@node
def solo() -> int: ...


def test_unknown_node(compile_yaml):
    _, issues = compile_yaml(g("a: {fn: solo, next: [ghost]}"), solo)
    i = only(issues, "unknown_node")
    assert i.edge == ("a", "ghost") and "ghost" in i.message and "'a'" in i.message


@branch
def pick() -> Verdict: ...


def test_next_kind(compile_yaml):
    _, issues = compile_yaml(g("p: {fn: pick, next: [s]}\ns: {fn: solo}"), pick, solo)
    i = only(issues, "next_kind")
    assert i.node == "p" and "'p'" in i.message
    _, issues = compile_yaml(g("s: {fn: solo, next: {OK: t}}\nt: {fn: solo}"), solo)
    assert only(issues, "next_kind").node == "s"


def test_branch_uncovered(compile_yaml):
    _, issues = compile_yaml(g("p: {fn: pick, next: {OK: s}}\ns: {fn: solo}"), pick, solo)
    i = only(issues, "branch_uncovered")
    assert i.node == "p" and "RETRY" in i.message and "'p'" in i.message


def test_branch_unknown_member(compile_yaml):
    _, issues = compile_yaml(
        g("p: {fn: pick, next: {OK: s, RETRY: s, MAYBE: s}}\ns: {fn: solo}"), pick, solo
    )
    i = only(issues, "branch_unknown_member")
    assert i.node == "p" and "MAYBE" in i.message


def test_back_edge_not_from_branch(compile_yaml):
    _, issues = compile_yaml(g("a: {fn: solo, next: [b]}\nb: {fn: solo, next: [a]}"), solo)
    i = only(issues, "back_edge_not_from_branch")
    assert i.edge == ("b", "a") and "'b'" in i.message and "'a'" in i.message
    assert "put the @branch at the end of the loop" in i.message


def test_no_entry(compile_yaml):
    compiled, issues = compile_yaml("vgraph: 1\nnodes: {}")
    assert compiled is None
    only(issues, "no_entry")


@node(out="table")
def load() -> Table: ...


@node(out="table")
def drop_nulls(table: Table) -> Table: ...


@node
def summarize(table: Table) -> str: ...


def test_shadowing_is_a_name_conflict(compile_yaml):
    _, issues = compile_yaml(
        g("load: {fn: load, next: [drop_nulls]}\n"
          "drop_nulls: {fn: drop_nulls, next: [summarize]}\n"
          "summarize: {fn: summarize}"),
        load, drop_nulls, summarize,
    )  # fmt: skip
    i = only(issues, "name_conflict")
    assert i.node == "summarize"
    assert "'load'" in i.message and "'drop_nulls'" in i.message and "'table'" in i.message
    assert "rename one output (e.g. 'clean_table')" in i.message


def test_parallel_producers_conflict(compile_yaml):
    _, issues = compile_yaml(
        g("s: {fn: solo, next: [a, b]}\na: {fn: load, next: [m]}\n"
          "b: {fn: load, next: [m]}\nm: {fn: summarize}"),
        solo, load, summarize,
    )  # fmt: skip
    i = only(issues, "name_conflict")
    assert "'a'" in i.message and "'b'" in i.message


def test_missing_input_on_bypassing_path(compile_yaml):
    _, issues = compile_yaml(
        g("p: {fn: pick, next: {OK: a, RETRY: m}}\na: {fn: load, next: [m]}\nm: {fn: summarize}"),
        pick, load, summarize,
    )  # fmt: skip
    i = only(issues, "missing_input")
    assert i.node == "m" and "'table'" in i.message and "'a'" in i.message


@node(out="draft")
def generate(feedback: str = "") -> str: ...


@node(out="draft")
def generate_strict(feedback: str) -> str: ...


@node(out="feedback")
def validate(draft: str) -> str: ...


@branch
def check(feedback: str) -> Verdict: ...


LOOP = """
gen: {fn: GEN, next: [validate]}
validate: {fn: validate, next: [check]}
check: {fn: check, next: {RETRY: gen, OK: done}}
done: {fn: solo}
"""


def test_feedback_with_default(compile_yaml):
    compiled, issues = compile_yaml(
        g(LOOP.replace("GEN", "generate")), generate, validate, check, solo
    )
    assert issues == []
    assert compiled is not None
    b = compiled.bindings["gen"]["feedback"]
    assert b.feedback == ("validate",) and b.producers == ()
    assert not b.graph_input and b.has_default and b.default == ""
    assert compiled.inputs == {}


def test_feedback_needs_default(compile_yaml):
    _, issues = compile_yaml(
        g(LOOP.replace("GEN", "generate_strict")), generate_strict, validate, check, solo
    )
    i = only(issues, "feedback_needs_default")
    assert i.node == "gen" and "'feedback'" in i.message and "'validate'" in i.message


@node(out="attempt")
def attempt(attempt: int = 0) -> int: ...


@branch
def again(attempt: int) -> Verdict: ...


def test_self_feedback(compile_yaml):
    text = """
attempt: {fn: attempt, next: [again]}
again: {fn: again, next: {RETRY: attempt, OK: done}}
done: {fn: solo}
"""
    compiled, issues = compile_yaml(g(text), attempt, again, solo)
    assert issues == []
    assert compiled is not None
    b = compiled.bindings["attempt"]["attempt"]
    assert b.feedback == ("attempt",) and b.producers == () and not b.graph_input
    assert compiled.inputs == {}


def test_self_output_outside_a_loop_is_a_graph_input(compile_yaml):
    compiled, issues = compile_yaml(g("attempt: {fn: attempt}"), attempt)
    assert issues == []
    assert compiled is not None
    assert compiled.bindings["attempt"]["attempt"].graph_input


@node
def count(table: int) -> int: ...


def test_type_mismatch(compile_yaml):
    _, issues = compile_yaml(g("load: {fn: load, next: [c]}\nc: {fn: count}"), load, count)
    i = only(issues, "type_mismatch")
    assert i.node == "c" and "'load'" in i.message and "'table'" in i.message


@node
def split(sep: str = ",") -> list[str]: ...


def test_optional_graph_input(compile_yaml):
    compiled, issues = compile_yaml(g("split: {fn: split}"), split)
    assert issues == []
    assert compiled is not None
    assert compiled.inputs["sep"].has_default and compiled.inputs["sep"].default == ","
    assert compiled.bindings["split"]["sep"].graph_input


@node
def needs_int(x: int) -> None: ...


@node
def needs_str(x: str) -> None: ...


def test_input_type_conflict(compile_yaml):
    _, issues = compile_yaml(
        g("a: {fn: needs_int, next: [b]}\nb: {fn: needs_str}"), needs_int, needs_str
    )
    i = only(issues, "input_type_conflict")
    assert "'x'" in i.message and "'a'" in i.message and "'b'" in i.message


def test_registry_import_issues_are_not_compile_issues():
    reg = Registry.of(solo)
    reg.issues.append(ImportIssue("broken", "SyntaxError: boom"))
    compiled, issues = compile_graph(parse_graph_yaml(g(f"a: {{fn: '{ref_of(solo)}'}}")), reg)
    assert issues == [] and compiled is not None


@node(out="feedback")
def seed() -> str: ...


def test_forward_and_feedback_producers_conflict(compile_yaml):
    _, issues = compile_yaml(
        g("seed: {fn: seed, next: [gen]}\n" + LOOP.replace("GEN", "generate")),
        seed, generate, validate, check, solo,
    )  # fmt: skip
    assert set(codes(issues)) == {"name_conflict"}
    i = next(i for i in issues if i.node == "gen")
    assert "'feedback'" in i.message and "seed" in i.message and "validate" in i.message


@node
def join(sep: str) -> None: ...


def test_graph_input_required_if_any_consumer_requires_it(compile_yaml):
    compiled, issues = compile_yaml(
        g("split: {fn: split, next: [join]}\njoin: {fn: join}"), split, join
    )
    assert issues == [] and compiled is not None
    assert not compiled.inputs["sep"].has_default


@branch
def check_draft(draft: str) -> Verdict: ...


def test_feedback_producers_conflict(compile_yaml):
    _, issues = compile_yaml(
        g("gen: {fn: generate, next: [a]}\na: {fn: validate, next: [b]}\n"
          "b: {fn: validate, next: [check]}\n"
          "check: {fn: check_draft, next: {RETRY: gen, OK: done}}\ndone: {fn: solo}"),
        generate, validate, check_draft, solo,
    )  # fmt: skip
    i = only(issues, "name_conflict")
    assert i.node == "gen" and "'a'" in i.message and "'b'" in i.message


class XY(Enum):
    X = "x"
    Y = "y"


@branch
def b1() -> XY: ...


@node(out="a_out")
def make_a() -> int: ...


@node(out="b_out")
def make_b() -> int: ...


@node
def join_ab(a_out: int, b_out: int) -> None: ...


@node
def read_a(a_out: int) -> None: ...


def test_parallel_join_is_not_missing_input(compile_yaml):
    compiled, issues = compile_yaml(
        g("src: {fn: solo, next: [a, b]}\na: {fn: make_a, next: [j]}\n"
          "b: {fn: make_b, next: [j]}\nj: {fn: join_ab}"),
        solo, make_a, make_b, join_ab,
    )  # fmt: skip
    assert issues == [] and compiled is not None
    assert compiled.bindings["j"]["a_out"].producers == ("a",)
    assert compiled.bindings["j"]["b_out"].producers == ("b",)


def test_missing_input_when_other_arm_joins(compile_yaml):
    _, issues = compile_yaml(
        g("b1: {fn: b1, next: {X: a, Y: c}}\na: {fn: make_a, next: [j]}\n"
          "c: {fn: solo, next: [j]}\nj: {fn: read_a}"),
        b1, make_a, solo, read_a,
    )  # fmt: skip
    i = only(issues, "missing_input")
    assert i.node == "j" and "'a_out'" in i.message and "'a'" in i.message


def test_many_branches_fall_back_to_path_check(compile_yaml):
    # 13 two-exit branches = 8192 combinations, above the enumeration cap.
    chain = [f"s{i}: {{fn: b1, next: {{X: s{i + 1}, Y: s{i + 1}}}}}" for i in range(13)]
    chain[-1] = "s12: {fn: b1, next: {X: a, Y: a}}"
    compiled, issues = compile_yaml(
        g("\n".join([*chain, "a: {fn: make_a, next: [j]}", "j: {fn: read_a}"])), b1, make_a, read_a
    )
    assert issues == [] and compiled is not None
