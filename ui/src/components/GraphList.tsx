interface Props {
  graphs: string[];
  current: string | null;
  dirty: boolean;
  onOpen: (name: string) => void;
  onNew: () => void;
  onSave: () => void;
  onDuplicate: () => void;
  onDelete: () => void;
}

export function GraphList(p: Props) {
  const open = p.current !== null;
  return (
    <div className="graph-list">
      <select
        aria-label="Graph"
        value={p.current ?? ""}
        onChange={(e) => e.target.value && p.onOpen(e.target.value)}
      >
        {!open && <option value="">Select a graph…</option>}
        {p.graphs.map((g) => (
          <option key={g} value={g}>
            {g}
          </option>
        ))}
      </select>
      {p.dirty && <span className="unsaved" title="Unsaved changes">Unsaved</span>}
      <button onClick={p.onNew}>New</button>
      <button onClick={p.onSave} disabled={!open}>
        Save
      </button>
      <button onClick={p.onDuplicate} disabled={!open}>
        Duplicate
      </button>
      <button onClick={p.onDelete} disabled={!open} className="danger">
        Delete
      </button>
    </div>
  );
}
