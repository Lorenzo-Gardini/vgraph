import { Background, ReactFlow } from "@xyflow/react";
import { useEffect, useState } from "react";
import { api } from "./api/client";
import type { FlowEdge, FlowNode } from "./logic/graphModel";
import { toFlow } from "./logic/graphModel";
import { layout } from "./logic/layout";

// Placeholder shell: the real editor/runner UI arrives in later tasks.
export default function App() {
  const [flow, setFlow] = useState<{ nodes: FlowNode[]; edges: FlowEdge[] }>({
    nodes: [],
    edges: [],
  });
  useEffect(() => {
    (async () => {
      const [name] = await api.listGraphs();
      if (!name) return;
      const [{ graph }, { functions }] = await Promise.all([api.getGraph(name), api.functions()]);
      const { nodes, edges } = toFlow(graph, Object.fromEntries(functions.map((f) => [f.ref, f])));
      setFlow({ nodes: layout(nodes, edges), edges });
    })().catch(console.error);
  }, []);
  return (
    <div style={{ height: "100vh" }}>
      <h1 style={{ position: "absolute", zIndex: 1, margin: 8 }}>vgraph</h1>
      <ReactFlow nodes={flow.nodes} edges={flow.edges} fitView>
        <Background />
      </ReactFlow>
    </div>
  );
}
