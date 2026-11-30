import { useMemo, useState } from "react";
import type { FunctionView, RegistryError } from "../api/types";
import { accepted } from "../logic/graphModel";

export const DRAG_TYPE = "application/x-vgraph-fn";

const names = (xs: { name: string }[]) => xs.map((x) => x.name).join(", ") || "∅";

export function signature(f: FunctionView): string {
  return `${names(f.params)} → ${f.kind === "branch" ? f.members.join("|") : names(f.outputs)}`;
}

interface Props {
  functions: FunctionView[];
  errors: RegistryError[];
  onAdd: ((f: FunctionView) => void) | null; // null: no graph open
}

export function Palette({ functions, errors, onAdd }: Props) {
  const [query, setQuery] = useState("");
  const groups = useMemo(() => {
    const q = query.trim().toLowerCase();
    const by = new Map<string, FunctionView[]>();
    for (const f of functions)
      if (!q || f.ref.toLowerCase().includes(q))
        by.set(f.module, [...(by.get(f.module) ?? []), f]);
    return [...by.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [functions, query]);

  return (
    <aside className="palette" aria-label="Functions">
      <div className="palette-head">
        <h2>Functions</h2>
        <input
          type="search"
          placeholder="Search functions"
          aria-label="Search functions"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
      <div className="palette-body">
        {errors.map((e) => (
          <div key={e.module} className="registry-error" role="alert">
            <strong>{e.module}</strong> failed to load: {e.message}
          </div>
        ))}
        {groups.map(([module, fns]) => (
          <section key={module}>
            <h3>{module}</h3>
            {fns.map((f) => {
              const acc = accepted(f);
              return (
                <button
                  key={f.ref}
                  className="fn-item"
                  draggable={!!onAdd}
                  disabled={!onAdd}
                  onDragStart={(e) => e.dataTransfer.setData(DRAG_TYPE, f.ref)}
                  onClick={() => onAdd?.(f)}
                  title={`${f.ref}\nDrag onto the canvas or press Enter to add`}
                >
                  <span className="fn-name">
                    {f.kind === "branch" && <span className="node-icon choice small" aria-hidden />}
                    {f.name}
                  </span>
                  <span className="fn-sig">{signature(f)}</span>
                  {acc.length > 0 && <span className="badge handles inline">handles {acc.join(", ")}</span>}
                </button>
              );
            })}
          </section>
        ))}
        {groups.length === 0 && <p className="muted">No functions match.</p>}
      </div>
    </aside>
  );
}
