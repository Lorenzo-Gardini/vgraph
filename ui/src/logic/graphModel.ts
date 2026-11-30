import type { Edge, Node } from "@xyflow/react";
import type { FunctionView, GraphFile } from "../api/types";

export interface FlowNodeData extends Record<string, unknown> {
  fn: string;
  isBranch: boolean;
  members: string[];
}
export interface FlowEdgeData extends Record<string, unknown> {
  back: boolean;
  exit: string;
}
export type FlowNode = Node<FlowNodeData>;
export type FlowEdge = Edge<FlowEdgeData>;

const edgeId = (src: string, dst: string, exit: string) => `${src}->${dst}:${exit}`;

/** Same DFS as topology.py: roots are entries, then non-branches, then everything. */
export function backEdges(graph: GraphFile): Set<string> {
  const names = Object.keys(graph.nodes);
  const out = new Map<string, [string, string][]>();
  for (const n of names) {
    const next = graph.nodes[n]!.next;
    const pairs: [string, string][] = Array.isArray(next)
      ? next.map((t) => [t, ""])
      : Object.entries(next).map(([m, t]) => [t, m]);
    out.set(n, pairs.filter(([t]) => t in graph.nodes));
  }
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
      data: { fn: spec.fn, isBranch, members: fns[spec.fn]?.members ?? [] },
    });
    const pairs = Array.isArray(spec.next)
      ? spec.next.map((t): [string, string] => [t, ""])
      : Object.entries(spec.next).map(([m, t]): [string, string] => [t, m]);
    for (const [dst, exit] of pairs) {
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
