import { MarkerType, type Edge } from "@xyflow/react";
import type { FunctionView, IssueView } from "../api/types";
import type { NodeBoxNode } from "../components/NodeBox";
import { BACK_HANDLE, type FlowEdge, type FlowNode } from "./graphModel";

export type Selection = { kind: "node" | "edge"; id: string } | null;

export const short = (ref: string) => {
  const [mod = "", fn = ""] = ref.split(":");
  return `${mod.split(".").pop()}:${fn}`;
};

/** Laid-out flow + issues + selection → what React Flow renders. */
export function buildView(
  flow: { nodes: FlowNode[]; edges: FlowEdge[] },
  fns: Record<string, FunctionView>,
  issues: IssueView[],
  selection: Selection,
): { nodes: NodeBoxNode[]; edges: Edge[] } {
  const count = new Map<string, number>();
  for (const i of issues) if (i.node) count.set(i.node, (count.get(i.node) ?? 0) + 1);
  const nodes = flow.nodes.map((n) => {
    const used = flow.edges.filter((e) => e.source === n.id).map((e) => e.data!.exit);
    const members = fns[n.data.fn]?.members ?? n.data.members;
    return {
      ...n,
      type: "fn" as const,
      selected: selection?.kind === "node" && selection.id === n.id,
      data: {
        ...n.data,
        members,
        subtitle: short(n.data.fn),
        issues: count.get(n.id) ?? 0,
        exits: [...new Set([...members, ...used.filter(Boolean)])],
      },
    };
  });

  const bad = new Set(issues.flatMap((i) => (i.edge ? [`${i.edge[0]}->${i.edge[1]}`] : [])));
  const edges = flow.edges.map((e) => {
    const selected = selection?.kind === "edge" && selection.id === e.id;
    const color = selected ? "#0972d3" : bad.has(`${e.source}->${e.target}`) ? "#d13212" : "#8d99a8";
    return {
      ...e,
      type: "smoothstep",
      ...(e.data?.back ? { targetHandle: BACK_HANDLE } : {}),
      pathOptions: { offset: 28, borderRadius: 8 },
      selected,
      markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
      style: { stroke: color, strokeWidth: selected ? 2 : 1.5, strokeDasharray: e.data?.back ? "6 4" : undefined },
    };
  });
  return { nodes, edges };
}
