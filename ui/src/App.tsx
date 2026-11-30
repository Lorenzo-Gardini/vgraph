import type { Connection, Edge, ReactFlowInstance } from "@xyflow/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { connectEvents } from "./api/client";
import type { FunctionView, IssueView } from "./api/types";
import { Canvas } from "./components/Canvas";
import { GraphList } from "./components/GraphList";
import { IssueList } from "./components/IssueList";
import type { NodeBoxNode } from "./components/NodeBox";
import { NodePanel } from "./components/NodePanel";
import { Palette } from "./components/Palette";
import { RunDialog } from "./components/RunDialog";
import { RunHistory } from "./components/RunHistory";
import { EMPTY, useEditorDoc } from "./hooks/useEditorDoc";
import { useRun } from "./hooks/useRun";
import { addEdge, addNode, removeEdge, removeNode, toFlow } from "./logic/graphModel";
import { NODE_W, layout, nodeHeight } from "./logic/layout";
import { STATUS_COLOR } from "./logic/status";
import { buildView, type Selection } from "./logic/view";

export default function App() {
  const doc = useEditorDoc();
  const { name, graph, setGraph, fns, issues, dirty } = doc;
  const runs = useRun(name);
  const { run } = runs;
  const [selection, setSelection] = useState<Selection>(null);
  const [dialog, setDialog] = useState(false);
  const rf = useRef<ReactFlowInstance<NodeBoxNode, Edge>>();

  const { onEvent: docEvent, resync: docResync } = doc;
  const { onEvent: runEvent, resync: runResync } = runs;
  useEffect(
    () =>
      connectEvents(
        (ev) => {
          docEvent(ev);
          runEvent(ev);
        },
        () => {
          docResync();
          runResync();
        },
      ),
    [docEvent, runEvent, docResync, runResync],
  );
  useEffect(() => setSelection(null), [name]);

  // Structure → layout; only recomputed when the graph or the registry changes.
  const flow = useMemo(() => {
    const { nodes, edges } = toFlow(graph, fns);
    return { nodes: layout(nodes, edges), edges };
  }, [graph, fns]);
  const { nodes, edges } = useMemo(
    () => buildView(flow, fns, issues, selection, run),
    [flow, fns, issues, selection, run],
  );

  // Fit the view when a graph opens, nodes are added/removed, or the inspector resizes the canvas.
  const nodeCount = flow.nodes.length;
  const panelNode = run && selection?.kind === "node" ? selection.id : null;
  const inspecting = panelNode !== null;
  useEffect(() => {
    const t = setTimeout(() => rf.current?.fitView({ maxZoom: 1, padding: 0.2, duration: 200 }), 50);
    return () => clearTimeout(t);
  }, [name, nodeCount, inspecting]);

  const add = (f: FunctionView) =>
    setGraph((g0) => {
      const [g, id] = addNode(g0, f);
      setSelection({ kind: "node", id }); // id comes from the same g0 the node is added to
      return g;
    });
  const onConnect = (c: Connection) => setGraph((g) => addEdge(g, c.source, c.target, c.sourceHandle ?? ""));
  const onDelete = ({ nodes: ns, edges: es }: { nodes: { id: string }[]; edges: Edge[] }) => {
    setGraph((g0) => {
      let g = g0;
      for (const e of es) g = removeEdge(g, e.source, e.target, (e.data?.exit as string) ?? "");
      for (const n of ns) g = removeNode(g, n.id);
      return g;
    });
    setSelection(null);
  };

  const pick = (i: IssueView) => {
    const at = (id: string) => flow.nodes.find((n) => n.id === id);
    const center = (x: number, y: number) =>
      rf.current?.setCenter(x, y, { zoom: Math.max(rf.current.getZoom(), 0.9), duration: 300 });
    const mid = (n: (typeof flow.nodes)[number]) => ({
      x: n.position.x + NODE_W / 2,
      y: n.position.y + nodeHeight(n.data) / 2,
    });
    if (i.node) {
      const n = at(i.node);
      setSelection({ kind: "node", id: i.node });
      if (n) center(mid(n).x, mid(n).y);
    } else if (i.edge) {
      const e = flow.edges.find((x) => x.source === i.edge![0] && x.target === i.edge![1]);
      const [a, b] = [at(i.edge[0]), at(i.edge[1])];
      if (e) setSelection({ kind: "edge", id: e.id });
      if (a && b) center((mid(a).x + mid(b).x) / 2, (mid(a).y + mid(b).y) / 2);
    }
  };

  const confirmDiscard = () => !dirty || window.confirm("Discard unsaved changes?");
  const fail = (e: unknown) => window.alert(`Request failed: ${e}`);

  const valid = name !== null && issues.length === 0;
  const runTitle = !valid ? "Fix all issues to run" : dirty ? "Save the graph to run it" : "Run this graph";
  return (
    <div className="app">
      <header className="topbar">
        <span className="brand">vgraph</span>
        <GraphList
          graphs={doc.graphs}
          current={name}
          dirty={dirty}
          onOpen={(n) => confirmDiscard() && doc.open(n).catch(fail)}
          onNew={() => confirmDiscard() && doc.create(EMPTY).catch(fail)}
          onSave={() => doc.save().catch(fail)}
          onDuplicate={() => doc.create(graph).catch(fail)}
          onDelete={() => doc.remove().catch(fail)}
        />
        {doc.notice && (
          <span className="notice" role="status">
            {doc.notice}
            {name && (
              <button className="link" onClick={() => confirmDiscard() && doc.open(name).catch(fail)}>
                Reload
              </button>
            )}
          </span>
        )}
        <span className="spacer" />
        {name && (
          <span className={valid ? "validity ok" : "validity bad"}>
            {valid ? "Valid" : `${issues.length} issue${issues.length === 1 ? "" : "s"}`}
          </span>
        )}
        {name && (
          <RunHistory
            runs={runs.history}
            current={run?.runId ?? null}
            onPick={(id) => runs.show(id).catch(fail)}
          />
        )}
        <button className="primary" disabled={!valid || dirty} title={runTitle} onClick={() => setDialog(true)}>
          ▶ Run
        </button>
      </header>
      <div className="body">
        <Palette
          functions={doc.functions}
          errors={doc.registryErrors}
          onAdd={name === null || run ? null : add}
        />
        <main className="main">
          {run && (
            <div className="run-bar" role="status">
              <span className="run-label">Run</span>
              <code title={run.runId}>{run.runId.slice(0, 8)}</code>
              <span className={`chip ${run.status === "stopped" ? "skipped" : run.status}`}>{run.status}</span>
              <span className="muted">started {new Date(run.startedAt).toLocaleTimeString()}</span>
              <span className="spacer" />
              {run.status === "running" && (
                <button className="danger" onClick={runs.stop}>
                  ■ Stop
                </button>
              )}
              <button onClick={runs.close} title="Leave the run view and edit the graph">
                Back to editor
              </button>
            </div>
          )}
          <Canvas
            readOnly={run !== null}
            nodes={nodes}
            edges={edges}
            onInit={(i) => (rf.current = i)}
            onConnect={onConnect}
            onDelete={onDelete}
            onSelect={setSelection}
            onDropFn={(ref) => fns[ref] && name !== null && add(fns[ref])}
            empty={
              name === null
                ? "Create or open a graph to start."
                : nodeCount === 0
                  ? "Drag a function from the palette to add the first node."
                  : null
            }
          />
          {run && (
            <div className="legend" aria-hidden>
              {Object.entries(STATUS_COLOR).map(([s, c]) => (
                <span key={s}>
                  <i style={{ background: c }} />
                  {s}
                </span>
              ))}
            </div>
          )}
          {name !== null && !run && <IssueList issues={issues} onPick={pick} />}
        </main>
        {run && panelNode && (
          <NodePanel key={`${run.runId}/${panelNode}`} run={run} node={panelNode} onClose={() => setSelection(null)} />
        )}
      </div>
      {dialog && name && (
        <RunDialog
          graph={name}
          skeleton={doc.skeleton}
          onRun={async (inputs) => {
            await runs.start(inputs);
            setSelection(null);
          }}
          onClose={() => setDialog(false)}
        />
      )}
    </div>
  );
}
