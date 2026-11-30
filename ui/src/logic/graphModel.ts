import type { Edge, Node } from "@xyflow/react";
import type { FunctionView, GraphFile, NodeSpec } from "../api/types";

export interface FlowNodeData extends Record<string, unknown> {
  fn: string;
  isBranch: boolean;
  members: string[];
  handles: string[]; // exception types accepted by any param
}
export interface FlowEdgeData extends Record<string, unknown> {
  back: boolean;
  exit: string;
}
export type FlowNode = Node<FlowNodeData>;
export type FlowEdge = Edge<FlowEdgeData>;

export const accepted = (f: FunctionView | undefined) => [
  ...new Set(f?.params.flatMap((p) => p.accepts) ?? []),
];

/** Back edges enter on the left so they route around the column instead of through it. */
export const BACK_HANDLE = "back";

export const edgeId = (src: string, dst: string, exit: string) => `${src}->${dst}:${exit}`;

/** Outgoing (target, exit) pairs; repeated list targets collapse to one edge, as in topology.py. */
export function pairs(spec: NodeSpec): [string, string][] {
  return Array.isArray(spec.next)
    ? [...new Set(spec.next)].map((t) => [t, ""])
    : Object.entries(spec.next).map(([m, t]) => [t, m]);
}

/** Same DFS as topology.py: roots are entries, then non-branches, then everything. */
export function backEdges(graph: GraphFile): Set<string> {
  const names = Object.keys(graph.nodes);
  const out = new Map<string, [string, string][]>();
  for (const n of names) out.set(n, pairs(graph.nodes[n]!).filter(([t]) => t in graph.nodes));
  const hasIn = new Set([...out.values()].flatMap((es) => es.map(([t]) => t)));
  const isBranch = (n: string) => !Array.isArray(graph.nodes[n]!.next);
  const roots = [
    ...names.filter((n) => !hasIn.has(n)),
    ...names.filter((n) => !isBranch(n)),
    ...names,
  ];
  const back = new Set<string>();
  const visited = new Set<string>();
  const dfs = (n: string, stack: string[]) => {
    visited.add(n);
    stack.push(n);
    for (const [t, exit] of out.get(n)!) {
      if (stack.includes(t)) back.add(edgeId(n, t, exit));
      else if (!visited.has(t)) dfs(t, stack);
    }
    stack.pop();
  };
  for (const r of roots) if (!visited.has(r)) dfs(r, []);
  return back;
}

export function toFlow(
  graph: GraphFile,
  fns: Record<string, FunctionView>,
): { nodes: FlowNode[]; edges: FlowEdge[] } {
  const back = backEdges(graph);
  const nodes: FlowNode[] = [];
  const edges: FlowEdge[] = [];
  for (const [id, spec] of Object.entries(graph.nodes)) {
    const isBranch = !Array.isArray(spec.next);
    nodes.push({
      id,
      type: "fn",
      position: { x: 0, y: 0 },
      data: {
        fn: spec.fn,
        isBranch,
        members: fns[spec.fn]?.members ?? [],
        handles: accepted(fns[spec.fn]),
      },
    });
    for (const [dst, exit] of pairs(spec)) {
      const eid = edgeId(id, dst, exit);
      edges.push({
        id: eid,
        source: id,
        target: dst,
        ...(exit ? { sourceHandle: exit } : {}),
        data: { back: back.has(eid), exit },
      });
    }
  }
  return { nodes, edges };
}

export function fromFlow(nodes: FlowNode[], edges: FlowEdge[]): GraphFile {
  const graph: GraphFile = { vgraph: 1, nodes: {} };
  for (const n of nodes) {
    const mine = edges.filter((e) => e.source === n.id);
    graph.nodes[n.id] = {
      fn: n.data.fn,
      next: n.data.isBranch
        ? Object.fromEntries(mine.map((e) => [e.sourceHandle ?? e.data?.exit ?? "", e.target]))
        : mine.map((e) => e.target),
    };
  }
  return graph;
}

export function newNodeId(fnName: string, existing: Set<string>): string {
  if (!existing.has(fnName)) return fnName;
  let i = 2;
  while (existing.has(`${fnName}_${i}`)) i++;
  return `${fnName}_${i}`;
}

// Editor operations: pure, returning a new graph (the GraphFile is the editor's source of truth).
const copy = (g: GraphFile): GraphFile => structuredClone(g);

export function addNode(graph: GraphFile, fn: FunctionView): [GraphFile, string] {
  const g = copy(graph);
  const id = newNodeId(fn.name, new Set(Object.keys(g.nodes)));
  g.nodes[id] = { fn: fn.ref, next: fn.kind === "branch" ? {} : [] };
  return [g, id];
}

/** Connects src to dst; on a branch, `exit` is the member and replaces its previous target. */
export function addEdge(graph: GraphFile, src: string, dst: string, exit: string): GraphFile {
  const g = copy(graph);
  const spec = g.nodes[src];
  if (!spec) return graph;
  if (Array.isArray(spec.next)) {
    if (!spec.next.includes(dst)) spec.next.push(dst);
  } else if (exit) spec.next[exit] = dst;
  return g;
}

export function removeEdge(graph: GraphFile, src: string, dst: string, exit: string): GraphFile {
  const g = copy(graph);
  const spec = g.nodes[src];
  if (!spec) return graph;
  if (Array.isArray(spec.next)) spec.next = spec.next.filter((t) => t !== dst);
  else if (spec.next[exit] === dst) delete spec.next[exit];
  return g;
}

/** Deletes the node and every reference to it. */
export function removeNode(graph: GraphFile, id: string): GraphFile {
  let g = copy(graph);
  delete g.nodes[id];
  for (const [src, spec] of Object.entries(g.nodes))
    for (const [dst, exit] of pairs(spec)) if (dst === id) g = removeEdge(g, src, dst, exit);
  return g;
}
