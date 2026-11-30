import { useState } from "react";
import { api } from "../api/client";
import type { ExecutionView, ValueView } from "../api/types";
import { duration, nodeStatus, type RunView } from "../logic/run";

function Values({ title, values }: { title: string; values: Record<string, ValueView> }) {
  const entries = Object.entries(values);
  return (
    <section>
      <h3>{title}</h3>
      {entries.length === 0 && <p className="muted">None</p>}
      {entries.map(([k, v]) => (
        <div key={k} className="value">
          <div className="value-name">{k}</div>
          <pre className="code">
            {v.repr}
            {v.truncated && <span className="muted">…</span>}
          </pre>
        </div>
      ))}
    </section>
  );
}

interface Props {
  run: RunView;
  node: string;
  onClose: () => void;
}

/** Inspector for one node of the run on display; mount with key={node} so the picks reset. */
export function NodePanel({ run, node, onClose }: Props) {
  const execs = run.executions[node] ?? [];
  const [picked, setPicked] = useState<number | null>(null); // null: follow the latest
  const [full, setFull] = useState<Record<number, ExecutionView>>({});
  const [loading, setLoading] = useState(false);
  const status = nodeStatus(run, node);
  const shown = execs.find((e) => e.number === picked) ?? execs.at(-1);
  const ex = shown && (full[shown.number] ?? shown);
  const truncated =
    ex && [...Object.values(ex.inputs), ...Object.values(ex.outputs)].some((v) => v.truncated);

  const showAll = () => {
    if (!ex) return;
    setLoading(true);
    api
      .getExecution(run.runId, node, ex.number)
      .then((f) => setFull((m) => ({ ...m, [f.number]: f })), console.error)
      .finally(() => setLoading(false));
  };

  return (
    <aside className="node-panel" aria-label={`Node ${node}`}>
      <header>
        <div className="panel-title">
          <h2 title={node}>{node}</h2>
          <span className={`chip ${status}`}>{status}</span>
        </div>
        <button className="icon" onClick={onClose} aria-label="Close node panel">
          ×
        </button>
      </header>
      {execs.length > 1 && (
        <div className="exec-picker" role="group" aria-label="Execution">
          {execs.map((e) => (
            <button
              key={e.number}
              className={`${e.number === shown?.number ? "on" : ""} ${e.status}`}
              aria-pressed={e.number === shown?.number}
              title={`Execution #${e.number}: ${e.status}`}
              onClick={() => setPicked(e.number === execs.at(-1)!.number ? null : e.number)}
            >
              #{e.number}
            </button>
          ))}
        </div>
      )}
      <div className="panel-body">
        {!ex && <p className="muted">This node has not run yet.</p>}
        {ex && (
          <>
            <dl className="facts">
              {execs.length > 1 && (
                <>
                  <dt>Execution</dt>
                  <dd>
                    #{ex.number} · <span className={`chip small ${ex.status}`}>{ex.status}</span>
                  </dd>
                </>
              )}
              <dt>Duration</dt>
              <dd>{duration(ex) ?? (ex.status === "running" ? "running…" : "—")}</dd>
              {ex.branch_exit && (
                <>
                  <dt>Branch exit</dt>
                  <dd>
                    <code>{ex.branch_exit}</code>
                  </dd>
                </>
              )}
              {ex.skip_reason && (
                <>
                  <dt>Skipped</dt>
                  <dd>{ex.skip_reason}</dd>
                </>
              )}
            </dl>
            {ex.error && (
              <section className="error-box">
                <h3>Error</h3>
                <pre className="code">{ex.error}</pre>
                {ex.traceback && (
                  <details>
                    <summary>Traceback</summary>
                    <pre className="code">{ex.traceback}</pre>
                  </details>
                )}
              </section>
            )}
            {ex.status !== "skipped" && <Values title="Inputs" values={ex.inputs} />}
            {ex.status !== "skipped" && ex.status !== "running" && <Values title="Outputs" values={ex.outputs} />}
            {truncated && (
              <button onClick={showAll} disabled={loading}>
                {loading ? "Loading…" : "Show all"}
              </button>
            )}
          </>
        )}
      </div>
    </aside>
  );
}
