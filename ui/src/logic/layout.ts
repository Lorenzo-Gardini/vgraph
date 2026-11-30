import dagre from "@dagrejs/dagre";
import type { FlowEdge, FlowNode, FlowNodeData } from "./graphModel";

export const NODE_W = 200;
export const NODE_H = 56;

/** Extra rows: the "handles <Exc>" badge, and the member labels above a branch's exit handles. */
export const nodeHeight = (d: FlowNodeData) =>
  NODE_H + (d.handles.length ? 20 : 0) + (d.isBranch ? 20 : 0);

/** Top-to-bottom dagre layout; back edges are left out so loops don't distort the ranking. */
export function layout(nodes: FlowNode[], edges: FlowEdge[]): FlowNode[] {
  const g = new dagre.graphlib.Graph();
  g.setGraph({ rankdir: "TB", nodesep: 50, ranksep: 70 });
  g.setDefaultEdgeLabel(() => ({}));
  for (const n of nodes) g.setNode(n.id, { width: NODE_W, height: nodeHeight(n.data) });
  for (const e of edges) if (!e.data?.back) g.setEdge(e.source, e.target);
  dagre.layout(g);
  return nodes.map((n) => {
    const p = g.node(n.id);
    return { ...n, position: { x: p.x - NODE_W / 2, y: p.y - nodeHeight(n.data) / 2 } };
  });
}
