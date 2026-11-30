// Mirrors src/vgraph/server/{views,app}.py and src/vgraph/model.py.
export type Status = "pending" | "running" | "ok" | "failed" | "skipped";
export type RunStatus = "running" | "ok" | "failed" | "stopped";

export interface NodeSpec {
  fn: string;
  next: string[] | Record<string, string>;
}
export interface GraphFile {
  vgraph: 1;
  nodes: Record<string, NodeSpec>;
}

export interface ParamView {
  name: string;
  type: string;
  required: boolean;
  default: string | null;
  accepts: string[];
}
export interface FunctionView {
  ref: string;
  module: string;
  name: string;
  kind: string;
  params: ParamView[];
  outputs: { name: string; type: string }[];
  members: string[];
}
export interface RegistryError {
  module: string;
  message: string;
}
export interface FunctionsResponse {
  functions: FunctionView[];
  errors: RegistryError[];
}

export interface IssueView {
  code: string;
  message: string;
  node: string | null;
  edge: [string, string] | null;
}
export interface CheckResult {
  issues: IssueView[];
  skeleton: string;
}
export interface GraphResponse extends CheckResult {
  graph: GraphFile;
}

export interface ValueView {
  repr: string;
  truncated: boolean;
}
export interface ExecutionView {
  node: string;
  number: number;
  status: Status;
  inputs: Record<string, ValueView>;
  outputs: Record<string, ValueView>;
  error: string | null;
  traceback: string | null;
  skip_reason: string | null;
  branch_exit: string | null;
  started_at: string | null;
  ended_at: string | null;
}

export interface RunSummary {
  run_id: string;
  status: RunStatus;
  started_at: string;
}
export interface RunSnapshot extends RunSummary {
  graph: string;
  executions: Record<string, ExecutionView[]>;
}
export interface InputErrors {
  errors: string[];
}
export interface IssuesBody {
  issues: IssueView[];
}

export type ServerEvent =
  | { type: "node"; run_id: string; graph: string; execution: ExecutionView }
  | { type: "pass"; run_id: string; graph: string; target: string; reset: string[] }
  | { type: "run"; run_id: string; graph: string; status: RunStatus }
  | { type: "registry_changed" }
  | { type: "graph_changed"; name: string };
