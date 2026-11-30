import { useEffect, useRef, useState } from "react";
import { ApiError, type InputErrors, type IssuesBody } from "../api/client";

const key = (graph: string) => `vgraph.inputs.${graph}`;
function recall(graph: string): string | null {
  try {
    return localStorage.getItem(key(graph));
  } catch {
    return null; // storage blocked: start from the skeleton
  }
}
function remember(graph: string, inputs: string) {
  try {
    localStorage.setItem(key(graph), inputs);
  } catch {
    // storage blocked or full: inputs are just not remembered
  }
}

interface Props {
  graph: string;
  skeleton: string;
  onRun: (inputs: string) => Promise<void>;
  onClose: () => void;
}

export function RunDialog({ graph, skeleton, onRun, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [inputs, setInputs] = useState(() => recall(graph) ?? skeleton);
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    ref.current?.showModal();
  }, []);

  const submit = async () => {
    setBusy(true);
    setErrors([]);
    remember(graph, inputs);
    try {
      await onRun(inputs);
      onClose();
    } catch (e) {
      if (e instanceof ApiError && e.status === 422) setErrors((e.body as InputErrors).errors);
      else if (e instanceof ApiError && e.status === 409)
        setErrors((e.body as IssuesBody).issues.map((i) => `Graph is invalid: ${i.message}`));
      else setErrors([`Request failed: ${e}`]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <dialog ref={ref} className="run-dialog" onClose={onClose} aria-labelledby="run-title">
      <form
        method="dialog"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <header>
          <h2 id="run-title">Run {graph}</h2>
          <p className="muted">Inputs as YAML (or JSON). Values are checked against the declared types.</p>
        </header>
        <div className="run-dialog-body">
          <div className="field-head">
            <label htmlFor="run-inputs">Inputs</label>
            {inputs !== skeleton && (
              <button type="button" className="link" onClick={() => setInputs(skeleton)}>
                Reset to defaults
              </button>
            )}
          </div>
          <textarea
            id="run-inputs"
            className="code"
            spellCheck={false}
            value={inputs}
            onChange={(e) => setInputs(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) submit();
            }}
            rows={Math.min(14, Math.max(5, inputs.split("\n").length + 1))}
            autoFocus
            aria-invalid={errors.length > 0}
            aria-describedby={errors.length ? "run-errors" : undefined}
          />
          {errors.length > 0 && (
            <ul id="run-errors" className="form-errors" role="alert">
              {errors.map((m, i) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
          )}
        </div>
        <footer>
          <span className="muted hint">⌘/Ctrl + Enter to run</span>
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Starting…" : "▶ Start run"}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
