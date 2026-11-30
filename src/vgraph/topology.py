"""Structural facts about a graph file: forward/back edges, entries, reachability, exclusivity."""

from dataclasses import dataclass, field

from vgraph.model import GraphFile


@dataclass(frozen=True)
class Edge:
    src: str
    dst: str
    exit: str | None = None


@dataclass
class Topology:
    nodes: list[str]
    forward: list[Edge]
    back: list[Edge]
    entries: list[str]
    _dom: dict[str, set[str]] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        # Dominators on the forward DAG; entries hang off a virtual root.
        # shortcut: iterative set algorithm, O(n^2) sets, fine for hand-written graphs.
        everything = set(self.nodes)
        dom = {n: {n} if n in self.entries else set(everything) for n in self.nodes}
        changed = True
        while changed:
            changed = False
            for n in self.nodes:
                if n in self.entries:
                    continue
                new = {n} | set.intersection(*(dom[e.src] for e in self.preds(n)))
                if new != dom[n]:
                    dom[n], changed = new, True
        self._dom = dom

    def preds(self, n: str) -> list[Edge]:
        return [e for e in self.forward if e.dst == n]

    def succs(self, n: str) -> list[Edge]:
        return [e for e in self.forward if e.src == n]

    def _walk(
        self, starts: list[str], blocked: frozenset[str] | set[str] = frozenset()
    ) -> set[str]:
        seen: set[str] = set()
        todo = [s for s in starts if s not in blocked]
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            todo.extend(e.dst for e in self.succs(n) if e.dst not in blocked)
        return seen

    def ancestors(self, n: str) -> set[str]:
        seen: set[str] = set()
        todo = [e.src for e in self.preds(n)]
        while todo:
            m = todo.pop()
            if m not in seen:
                seen.add(m)
                todo.extend(e.src for e in self.preds(m))
        return seen - {n}

    def reachable(self, n: str) -> set[str]:
        return self._walk([e.dst for e in self.succs(n)]) - {n}

    def reachable_avoiding(self, n: str, blocked: set[str]) -> bool:
        return n in self._walk(self.entries, blocked)

    def exclusive(self, a: str, b: str) -> bool:
        # A branch takes exactly one member per pass, hence disjoint exit sets mean exclusive.
        for br in self._dom[a] & self._dom[b] - {a, b}:
            edges = self.succs(br)
            if all(e.exit is None for e in edges):
                continue
            exits = [
                {e.exit for e in edges if x == e.dst or x in self.reachable(e.dst)} for x in (a, b)
            ]
            if not exits[0] & exits[1]:
                return True
        return False


def build_topology(graph: GraphFile) -> Topology:
    nodes = list(graph.nodes)
    out: dict[str, list[Edge]] = {}
    for name, spec in graph.nodes.items():
        pairs = (
            [(None, t) for t in spec.next]
            if isinstance(spec.next, list)
            else list(spec.next.items())
        )
        edges = [Edge(name, t, m) for m, t in pairs if t in graph.nodes]
        out[name] = list(dict.fromkeys(edges))

    back: set[Edge] = set()
    visited: set[str] = set()
    has_any_in = {e.dst for n in nodes for e in out[n]}
    # Roots: no-incoming nodes, then non-branches, so a pure cycle is closed by a branch exit.
    roots = [n for n in nodes if n not in has_any_in]
    roots += [n for n in nodes if not isinstance(graph.nodes[n].next, dict)]
    for root in roots + nodes:
        if root in visited:
            continue
        visited.add(root)
        stack = [root]
        iters = [iter(out[root])]
        while stack:
            for e in iters[-1]:
                if e.dst in stack:
                    back.add(e)
                elif e.dst not in visited:
                    visited.add(e.dst)
                    stack.append(e.dst)
                    iters.append(iter(out[e.dst]))
                    break
            else:
                stack.pop()
                iters.pop()

    all_edges = [e for n in nodes for e in out[n]]
    forward = [e for e in all_edges if e not in back]
    back_list = [e for e in all_edges if e in back]
    has_in = {e.dst for e in forward}
    return Topology(nodes, forward, back_list, [n for n in nodes if n not in has_in])
