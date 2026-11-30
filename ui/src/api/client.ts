import type {
  CheckResult,
  FunctionsResponse,
  GraphFile,
  GraphResponse,
  InputErrors,
  IssuesBody,
  RunSnapshot,
  RunSummary,
  ServerEvent,
  ExecutionView,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: unknown,
  ) {
    super(`HTTP ${status}`);
  }
}

async function call<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : undefined;
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

const g = (name: string) => `/api/graphs/${encodeURIComponent(name)}`;

export const api = {
  functions: () => call<FunctionsResponse>("GET", "/api/functions"),
  listGraphs: async () => (await call<{ graphs: string[] }>("GET", "/api/graphs")).graphs,
  getGraph: (name: string) => call<GraphResponse>("GET", g(name)),
  putGraph: (name: string, graph: GraphFile) => call<CheckResult>("PUT", g(name), graph),
  deleteGraph: (name: string) => call<void>("DELETE", g(name)),
  validate: (graph: GraphFile) => call<CheckResult>("POST", "/api/validate", graph),
  listRuns: async (name: string) =>
    (await call<{ runs: RunSummary[] }>("GET", `${g(name)}/runs`)).runs,
  /** Rejects with ApiError: 409 body is IssuesBody, 422 body is InputErrors. */
  startRun: (name: string, inputs: string) =>
    call<{ run_id: string }>("POST", `${g(name)}/runs`, { inputs }),
  stopRun: (runId: string) => call<void>("POST", `/api/runs/${runId}/stop`),
  getRun: (runId: string) => call<RunSnapshot>("GET", `/api/runs/${runId}`),
  getExecution: (runId: string, node: string, number: number) =>
    call<ExecutionView>("GET", `/api/runs/${runId}/nodes/${encodeURIComponent(node)}/${number}`),
};
export type { InputErrors, IssuesBody };

/**
 * Opens /api/events and reconnects after drops; `onReopen` runs once a reconnection is up
 * (events were missed meanwhile). Returns a function that closes it for good.
 */
export function connectEvents(onMessage: (e: ServerEvent) => void, onReopen: () => void = () => {}): () => void {
  let ws: WebSocket | undefined;
  let closed = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const open = (retry: boolean) => {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/events`);
    if (retry) ws.onopen = onReopen;
    ws.onmessage = (m) => onMessage(JSON.parse(m.data as string) as ServerEvent);
    ws.onclose = () => {
      if (!closed) timer = setTimeout(open, 1000, true);
    };
  };
  open(false);
  return () => {
    closed = true;
    clearTimeout(timer);
    ws?.close();
  };
}
