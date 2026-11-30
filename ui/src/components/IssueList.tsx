import { useState } from "react";
import type { IssueView } from "../api/types";

interface Props {
  issues: IssueView[];
  onPick: (issue: IssueView) => void;
}

export function IssueList({ issues, onPick }: Props) {
  const [open, setOpen] = useState(true);
  return (
    <section className={open ? "issues open" : "issues"} aria-label="Issues">
      <button className="issues-head" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span className="chevron" aria-hidden>
          {open ? "▾" : "▸"}
        </span>
        Issues
        <span className={issues.length ? "count bad" : "count ok"}>{issues.length}</span>
      </button>
      {open && (
        <ul>
          {issues.length === 0 && <li className="muted">No issues. The graph is valid.</li>}
          {issues.map((i, k) => {
            const where = i.node ?? (i.edge ? `${i.edge[0]} → ${i.edge[1]}` : "graph");
            return (
              <li key={k}>
                <button disabled={!i.node && !i.edge} onClick={() => onPick(i)}>
                  <span className="issue-where">{where}</span>
                  <span className="issue-msg">{i.message}</span>
                  <code>{i.code}</code>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
