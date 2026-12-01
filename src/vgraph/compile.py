"""Compile a graph file against a registry: input bindings plus every static check."""

import math
from dataclasses import dataclass
from itertools import combinations, product
from typing import Any

from vgraph.model import GraphFile
from vgraph.registry import FunctionSpec, Param, Registry
from vgraph.topology import Topology, build_topology
from vgraph.typing_utils import is_compatible


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    node: str | None = None
    edge: tuple[str, str] | None = None


@dataclass(frozen=True)
class Binding:
    param: str
    producers: tuple[str, ...]  # forward ancestors producing the name (mutually exclusive)
    feedback: tuple[str, ...]  # in-loop producers reached only via back edge
    graph_input: bool
    has_default: bool
    default: Any


@dataclass(frozen=True)
class CompiledGraph:
    file: GraphFile
    topology: Topology
    specs: dict[str, FunctionSpec]  # by node id
    bindings: dict[str, dict[str, Binding]]  # node id -> param -> binding
    inputs: dict[str, Param]  # graph inputs (required + optional)


def _cyclic_reach(topo: Topology, start: str) -> set[str]:
    """Nodes reachable from ``start`` following forward and back edges."""
    edges = topo.forward + topo.back
    seen: set[str] = set()
    todo = [start]
    while todo:
        n = todo.pop()
        for e in edges:
            if e.src == n and e.dst not in seen:
                seen.add(e.dst)
                todo.append(e.dst)
    return seen


def _runs(topo: Topology, n: str, chosen: dict[str, str], memo: dict[str, bool]) -> bool:
    """Whether ``n`` runs in a pass where each branch in ``chosen`` takes that exit."""
    if n not in memo:
        memo[n] = n in topo.entries or any(
            (e.exit is None or chosen[e.src] == e.exit) and _runs(topo, e.src, chosen, memo)
            for e in topo.preds(n)
        )
    return memo[n]


def _bypassed(graph: GraphFile, topo: Topology, c: str, producers: list[str]) -> bool:
    """Whether some choice of one exit per upstream branch runs ``c`` but none of ``producers``."""
    ups = topo.ancestors(c)
    branches = [n for n in topo.nodes if n in ups and isinstance(graph.nodes[n].next, dict)]
    exits = [list(graph.nodes[n].next) for n in branches]
    if math.prod(len(m) for m in exits) > 4096:
        # shortcut: exhaustive branch enumeration capped at 4096 combinations,
        # fall back to path check beyond that
        return topo.reachable_avoiding(c, set(producers))
    for picked in product(*exits):
        chosen, memo = dict(zip(branches, picked, strict=True)), {}
        if _runs(topo, c, chosen, memo) and not any(
            _runs(topo, q, chosen, memo) for q in producers
        ):
            return True
    return False


def _structure(graph: GraphFile, registry: Registry, topo: Topology) -> list[Issue]:
    issues: list[Issue] = []
    if not topo.entries:
        issues.append(Issue("no_entry", "graph has no entry node"))
    for name, ns in graph.nodes.items():
        targets = ns.next if isinstance(ns.next, list) else list(ns.next.values())
        for t in dict.fromkeys(targets):
            if t not in graph.nodes:
                issues.append(
                    Issue("unknown_node", f"'{name}' -> unknown node '{t}'", name, (name, t))
                )
        spec = registry.functions.get(ns.fn)
        if spec is None:
            issues.append(
                Issue("unknown_function", f"node '{name}': unknown function '{ns.fn}'", name)
            )
            continue
        if spec.kind == "node" and isinstance(ns.next, dict):
            issues.append(
                Issue("next_kind", f"node '{name}' is a @node: 'next' must be a list", name)
            )
        elif spec.kind == "branch" and ns.next and isinstance(ns.next, list):
            issues.append(
                Issue(
                    "next_kind",
                    f"node '{name}' is a @branch: 'next' must map members to nodes",
                    name,
                )
            )
        elif spec.kind == "branch":
            mapped = ns.next if isinstance(ns.next, dict) else {}
            if missing := [m for m in spec.members if m not in mapped]:
                issues.append(
                    Issue(
                        "branch_uncovered",
                        f"branch '{name}' does not map member(s) {', '.join(missing)}",
                        name,
                    )
                )
            if extra := [m for m in mapped if m not in spec.members]:
                issues.append(
                    Issue(
                        "branch_unknown_member",
                        f"branch '{name}' maps unknown member(s) {', '.join(extra)}"
                        f" (known: {', '.join(spec.members)})",
                        name,
                    )
                )
    for e in topo.back:
        if e.exit is None:
            issues.append(
                Issue(
                    "back_edge_not_from_branch",
                    f"edge '{e.src}' -> '{e.dst}' closes a loop but does not leave a @branch exit;"
                    " put the @branch at the end of the loop so its exit closes the cycle",
                    e.src,
                    (e.src, e.dst),
                )
            )
    return issues


def compile_graph(graph: GraphFile, registry: Registry) -> tuple[CompiledGraph | None, list[Issue]]:
    """Bind every parameter to its producers; ``None`` is returned iff there are issues."""
    topo = build_topology(graph)
    issues = _structure(graph, registry, topo)
    specs = {
        n: registry.functions[ns.fn] for n, ns in graph.nodes.items() if ns.fn in registry.functions
    }
    bindings: dict[str, dict[str, Binding]] = {}
    inputs: dict[str, tuple[str, Param]] = {}  # name -> (first node declaring it, param)

    def producing(x: str, among: set[str]) -> list[str]:
        return [n for n in topo.nodes if n in among and n in specs and x in specs[n].outputs]

    def check_types(c: str, p: Param, producers: list[str]) -> None:
        for prod in producers:
            hint = specs[prod].outputs[p.name]
            if not is_compatible(hint, p.hint):
                issues.append(
                    Issue(
                        "type_mismatch",
                        f"'{prod}' produces '{p.name}' as {hint!r}, but '{c}' expects {p.hint!r}",
                        c,
                    )
                )

    for c, spec in specs.items():
        bindings[c] = {}
        for p in spec.params:
            x = p.name
            producers = producing(x, topo.ancestors(c))
            # c itself counts: in a loop a node can read its own output from the previous pass
            reach = topo.reachable(c) | {c}
            feedback = [f for f in producing(x, reach) if c in _cyclic_reach(topo, f)]
            if producers and feedback:
                issues.append(
                    Issue(
                        "name_conflict",
                        f"'{x}' read by '{c}' is produced both upstream ({', '.join(producers)})"
                        f" and in its loop ({', '.join(feedback)});"
                        f" rename one output (e.g. 'clean_{x}')",
                        c,
                    )
                )
            elif clashes := [
                (a, b)
                for a, b in combinations(producers or feedback, 2)
                if not topo.exclusive(a, b)
            ]:
                for a, b in clashes:
                    issues.append(
                        Issue(
                            "name_conflict",
                            f"'{x}' read by '{c}' is produced by both '{a}' and '{b}' on the same"
                            f" path; rename one output (e.g. 'clean_{x}')",
                            c,
                        )
                    )
            elif producers:
                if not p.has_default and _bypassed(graph, topo, c, producers):
                    issues.append(
                        Issue(
                            "missing_input",
                            f"'{c}' needs '{x}' but some choice of branch exits runs it without"
                            f" running {', '.join(f"'{n}'" for n in producers)}",
                            c,
                        )
                    )
                check_types(c, p, producers)
            elif feedback:
                if not p.has_default:
                    issues.append(
                        Issue(
                            "feedback_needs_default",
                            f"'{x}' reaches '{c}' only from a later pass"
                            f" ({', '.join(f"'{n}'" for n in feedback)}); give it a Python default",
                            c,
                        )
                    )
                check_types(c, p, feedback)
            elif x in inputs:
                first, q = inputs[x]
                if not (is_compatible(p.hint, q.hint) or is_compatible(q.hint, p.hint)):
                    issues.append(
                        Issue(
                            "input_type_conflict",
                            f"graph input '{x}' is {q.hint!r} in '{first}' but {p.hint!r} in '{c}'",
                            c,
                        )
                    )
                elif q.has_default and not p.has_default:  # required anywhere -> required
                    inputs[x] = (c, p)
            else:
                inputs[x] = (c, p)
            bindings[c][x] = Binding(
                x,
                tuple(producers),
                tuple(feedback),
                not producers and not feedback,
                p.has_default,
                p.default,
            )

    if issues:
        return None, issues
    return CompiledGraph(graph, topo, specs, bindings, {k: v for k, (_, v) in inputs.items()}), []
