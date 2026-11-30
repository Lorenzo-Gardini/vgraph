import type { ExecutionView, RunSnapshot, RunStatus, ServerEvent, Status } from "../api/types";

/** A run as the canvas shows it. */
export interface RunView {
  runId: string;
  graph: string;
  status: RunStatus;
  startedAt: string;
  executions: Record<string, ExecutionView[]>; // per node, sorted by number
  current: Record<string, number | null>; // execution giving the node's colour; null = reset by a pass
}

export const emptyRun = (runId: string, graph: string): RunView => ({
  runId,
  graph,
  status: "running",
  startedAt: new Date().toISOString(), // client clock; the snapshot of a replay carries the server's
  executions: {},
  current: {},
});

export function fromSnapshot(s: RunSnapshot): RunView {
  const current: Record<string, number> = {};
  for (const [n, es] of Object.entries(s.executions)) if (es.length) current[n] = es[es.length - 1]!.number;
  return { runId: s.run_id, graph: s.graph, status: s.status, startedAt: s.started_at, executions: s.executions, current };
}

/** Buffers an event of a run not on display: the newest `perRun` events of the newest `runs` runs. */
export function bufferEarly(buf: Map<string, ServerEvent[]>, runId: string, ev: ServerEvent, runs: number, perRun: number) {
  buf.set(runId, [...(buf.get(runId) ?? []), ev].slice(-perRun));
  if (buf.size > runs) buf.delete(buf.keys().next().value!);
}

/** Inserts or replaces by number; a finished execution is never replaced by an older running one. */
function upsert(list: ExecutionView[], ex: ExecutionView): ExecutionView[] {
  const old = list.find((e) => e.number === ex.number);
  if (old?.ended_at && !ex.ended_at) return list;
  return [...list.filter((e) => e.number !== ex.number), ex].sort((a, b) => a.number - b.number);
}

/** Applies one server event; events of other runs leave the view unchanged. */
export function applyEvent(v: RunView, ev: ServerEvent): RunView {
  if (!("run_id" in ev) || ev.run_id !== v.runId) return v;
  if (ev.type === "run") return { ...v, status: ev.status };
  if (ev.type === "node") {
    const ex = ev.execution;
    const list = upsert(v.executions[ex.node] ?? [], ex);
    const cur = v.current[ex.node];
    return {
      ...v,
      executions: { ...v.executions, [ex.node]: list },
      current: { ...v.current, [ex.node]: cur == null ? ex.number : Math.max(cur, ex.number) },
    };
  }
  const current = { ...v.current };
  for (const n of ev.reset) if (!latest(v, n) || latest(v, n)!.status !== "running") current[n] = null;
  return { ...v, current };
}

export const latest = (v: RunView, node: string): ExecutionView | undefined => v.executions[node]?.at(-1);

export function nodeStatus(v: RunView, node: string): Status {
  const n = v.current[node];
  return n == null ? "pending" : (v.executions[node]?.find((e) => e.number === n)?.status ?? "pending");
}

/** "1.23 s" between two ISO timestamps, or null while unfinished. */
export function duration(ex: ExecutionView): string | null {
  if (!ex.started_at || !ex.ended_at) return null;
  const ms = Date.parse(ex.ended_at) - Date.parse(ex.started_at);
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(2)} s`;
}
