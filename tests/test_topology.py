from vgraph.model import parse_graph_yaml
from vgraph.topology import Edge, build_topology


def topo(body: str):
    lines = [f"  {n}" for n in body.strip().splitlines()]
    return build_topology(parse_graph_yaml("vgraph: 1\nnodes:\n" + "\n".join(lines)))


def test_retry_loop():
    t = topo("""
download: {fn: m:f, next: [check]}
check: {fn: m:f, next: {RETRY: download, OK: process}}
process: {fn: m:f}
""")
    assert t.back == [Edge("check", "download", "RETRY")]
    assert t.entries == ["download"]
    assert [e.dst for e in t.forward] == ["check", "process"]


def test_self_loop_and_unknown_target():
    t = topo("a: {fn: m:f, next: [a, ghost]}")
    assert t.back == [Edge("a", "a")]
    assert t.forward == []
    assert t.entries == ["a"]


DIAMOND = """
by_format: {fn: m:f, next: {CSV: a, JSON: b}}
a: {fn: m:f, next: [m]}
b: {fn: m:f, next: [m]}
m: {fn: m:f}
"""


def test_diamond_exclusive_and_ancestors():
    t = topo(DIAMOND)
    assert t.exclusive("a", "b")
    assert not t.exclusive("a", "m")
    assert t.ancestors("m") == {"by_format", "a", "b"}
    assert t.reachable("by_format") == {"a", "b", "m"}
    assert not t.reachable_avoiding("m", {"a", "b"})
    assert t.reachable_avoiding("m", {"a"})


def test_member_shared_target_and_multi_member():
    t = topo("""
s: {fn: m:f, next: {CSV: a, JSON: a, XLSX: b}}
a: {fn: m:f}
b: {fn: m:f}
""")
    assert [e.exit for e in t.succs("s")] == ["CSV", "JSON", "XLSX"]
    assert t.exclusive("a", "b")


def test_same_member_both_not_exclusive():
    t = topo("""
s: {fn: m:f, next: {X: a, Y: a}}
a: {fn: m:f, next: [b, c]}
b: {fn: m:f}
c: {fn: m:f}
""")
    assert not t.exclusive("b", "c")


def test_fanout_not_exclusive():
    t = topo("""
x: {fn: m:f, next: [a, b]}
a: {fn: m:f}
b: {fn: m:f}
""")
    assert not t.exclusive("a", "b")


def test_bypass_not_exclusive():
    t = topo("""
s: {fn: m:f, next: [br, a]}
br: {fn: m:f, next: {X: a, Y: b}}
a: {fn: m:f}
b: {fn: m:f}
""")
    assert not t.exclusive("a", "b")


def test_loop_branch_listed_first_no_external_entry():
    t = topo("""
check: {fn: m:f, next: {RETRY: download, OK: process}}
download: {fn: m:f, next: [check]}
process: {fn: m:f}
""")
    assert t.back == [Edge("check", "download", "RETRY")]
    assert t.entries == ["download"]


def test_loop_branch_listed_first_with_external_entry():
    t = topo("""
check: {fn: m:f, next: {RETRY: download, OK: done}}
start: {fn: m:f, next: [download]}
download: {fn: m:f, next: [check]}
done: {fn: m:f}
""")
    assert t.back == [Edge("check", "download", "RETRY")]
    assert t.entries == ["start"]
