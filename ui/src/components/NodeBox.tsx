import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import type { FlowNodeData } from "../logic/graphModel";
import { nodeHeight } from "../logic/layout";

/** Back edges enter on the left so they route around the column instead of through it. */
export const BACK_HANDLE = "back";

export interface NodeBoxData extends FlowNodeData {
  subtitle: string;
  issues: number;
  exits: string[]; // branch members plus any exit already used in the file
}
export type NodeBoxNode = Node<NodeBoxData, "fn">;

export function NodeBox({ id, data, selected }: NodeProps<NodeBoxNode>) {
  const cls = ["node", data.isBranch && "branch", selected && "selected", data.issues && "invalid"];
  return (
    <div className={cls.filter(Boolean).join(" ")} style={{ height: nodeHeight(data) }}>
      <Handle type="target" position={Position.Top} />
      <Handle type="target" id={BACK_HANDLE} position={Position.Left} className="back-in" />
      <div className="node-main">
        <span className={data.isBranch ? "node-icon choice" : "node-icon"} aria-hidden>
          {data.isBranch ? "" : "ƒ"}
        </span>
        <div className="node-text">
          <div className="node-title" title={id}>
            {id}
          </div>
          <div className="node-sub" title={data.fn}>
            {data.isBranch ? `Choice · ${data.subtitle}` : data.subtitle}
          </div>
        </div>
      </div>
      {data.handles.length > 0 && (
        <span className="badge handles" title={`A parameter accepts ${data.handles.join(", ")}`}>
          handles {data.handles.join(", ")}
        </span>
      )}
      {data.issues > 0 && (
        <span className="badge issues" title={`${data.issues} issue(s)`}>
          {data.issues}
        </span>
      )}
      {data.isBranch ? (
        data.exits.map((m, i) => {
          const left = `${((i + 1) / (data.exits.length + 1)) * 100}%`;
          return (
            <div key={m}>
              <span className="exit-label" style={{ left }}>
                {m}
              </span>
              <Handle type="source" id={m} position={Position.Bottom} style={{ left }} />
            </div>
          );
        })
      ) : (
        <Handle type="source" position={Position.Bottom} />
      )}
    </div>
  );
}
