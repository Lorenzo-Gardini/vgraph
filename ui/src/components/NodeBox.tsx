import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import type { Status } from "../api/types";
import { BACK_HANDLE, type FlowNodeData } from "../logic/graphModel";
import { nodeHeight } from "../logic/layout";
import { STATUS_COLOR } from "../logic/status";

export interface NodeBoxData extends FlowNodeData {
  subtitle: string;
  issues: number;
  exits: string[]; // branch members plus any exit already used in the file
  status?: Status; // set while a run is on display
  runs?: number; // executions of this node in that run
}
export type NodeBoxNode = Node<NodeBoxData, "fn">;

export function NodeBox({ id, data, selected }: NodeProps<NodeBoxNode>) {
  const cls = [
    "node",
    data.isBranch && "branch",
    selected && "selected",
    data.issues && "invalid",
    data.status && `run ${data.status}`,
  ];
  const style = { height: nodeHeight(data), ...(data.status && { background: STATUS_COLOR[data.status] }) };
  return (
    <div className={cls.filter(Boolean).join(" ")} style={style}>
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
          {data.status && <span className="sr-only">Status: {data.status}</span>}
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
      {(data.runs ?? 0) > 1 && (
        <span className="badge runs" title={`Ran ${data.runs} times`}>
          ×{data.runs}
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
