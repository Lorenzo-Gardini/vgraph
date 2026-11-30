import {
  Background,
  BackgroundVariant,
  Controls,
  ReactFlow,
  type Connection,
  type Edge,
  type Node,
  type ReactFlowInstance,
} from "@xyflow/react";
import { DRAG_TYPE } from "./Palette";
import { NodeBox, type NodeBoxNode } from "./NodeBox";

const nodeTypes = { fn: NodeBox };

interface Props {
  nodes: NodeBoxNode[];
  edges: Edge[];
  onInit: (rf: ReactFlowInstance<NodeBoxNode, Edge>) => void;
  onConnect: (c: Connection) => void;
  onDelete: (d: { nodes: Node[]; edges: Edge[] }) => void;
  onSelect: (sel: { kind: "node" | "edge"; id: string } | null) => void;
  onDropFn: (ref: string) => void;
  empty: string | null; // hint shown over the canvas
  readOnly: boolean; // a run is on display: clicks inspect, nothing edits
}

// Positions come from layout() after every structural change, so nodes are not draggable.
export function Canvas(p: Props) {
  return (
    <div
      className="canvas"
      onDragOver={(e) => {
        if (!p.readOnly && e.dataTransfer.types.includes(DRAG_TYPE)) e.preventDefault();
      }}
      onDrop={(e) => {
        const ref = e.dataTransfer.getData(DRAG_TYPE);
        if (ref && !p.readOnly) p.onDropFn(ref);
      }}
    >
      <ReactFlow
        nodes={p.nodes}
        edges={p.edges}
        nodeTypes={nodeTypes}
        onInit={p.onInit}
        onConnect={p.onConnect}
        onDelete={p.onDelete}
        onNodeClick={(_, n) => p.onSelect({ kind: "node", id: n.id })}
        onEdgeClick={(_, e) => p.onSelect({ kind: "edge", id: e.id })}
        onPaneClick={() => p.onSelect(null)}
        nodesDraggable={false}
        nodesConnectable={!p.readOnly}
        edgesFocusable={!p.readOnly}
        deleteKeyCode={p.readOnly ? null : ["Backspace", "Delete"]}
        fitView
        fitViewOptions={{ maxZoom: 1, padding: 0.2 }}
        minZoom={0.2}
      >
        <Background variant={BackgroundVariant.Dots} gap={18} size={1.2} color="#c9cfd6" />
        <Controls showInteractive={false} position="bottom-right" />
      </ReactFlow>
      {p.empty && <div className="canvas-empty">{p.empty}</div>}
    </div>
  );
}
