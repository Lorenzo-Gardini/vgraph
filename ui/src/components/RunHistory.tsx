import type { RunSummary } from "../api/types";

const time = (iso: string) => new Date(iso).toLocaleTimeString();

interface Props {
  runs: RunSummary[];
  current: string | null;
  onPick: (runId: string) => void;
}

export function RunHistory({ runs, current, onPick }: Props) {
  return (
    <select
      className="run-history"
      aria-label="Run history"
      value={current ?? ""}
      disabled={runs.length === 0}
      onChange={(e) => e.target.value && onPick(e.target.value)}
    >
      <option value="">{runs.length ? "Recent runs…" : "No runs yet"}</option>
      {runs.map((r) => (
        <option key={r.run_id} value={r.run_id}>
          {r.run_id.slice(0, 8)} · {time(r.started_at)} · {r.status}
        </option>
      ))}
    </select>
  );
}
