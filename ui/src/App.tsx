import { MarkerType, type Connection, type Edge, type ReactFlowInstance } from "@xyflow/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, connectEvents } from "./api/client";
import type { FunctionView, GraphFile, IssueView, RegistryError } from "./api/types";
import { Canvas } from "./components/Canvas";
import { GraphList } from "./components/GraphList";
import { IssueList } from "./components/IssueList";
import { BACK_HANDLE, type NodeBoxNode } from "./components/NodeBox";
import { Palette } from "./components/Palette";
import { addEdge, addNode, removeEdge, removeNode, toFlow } from "./logic/graphModel";
import { NODE_W, layout, nodeHeight } from "./logic/layout";

const NAME = /^[A-Za-z0-9_-]+$/;
const EMPTY: GraphFile = { vgraph: 1, nodes: {} };
type Selection = { kind: "node" | "edge"; id: string } | null;

const short = (ref: string) => {
  const [mod = "", fn = ""] = ref.split(":");
  return `${mod.split(".").pop()}:${fn}`;
};

function askName(message: string, initial = ""): string | null {
  const name = window.prompt(message, initial)?.trim();
  if (!name) return null;
  if (NAME.test(name)) return name;
  window.alert("Graph names may only contain letters, digits, '_' and '-'.");
  return null;
}

export default function App() {
  const [functions, setFunctions] = useState<FunctionView[]>([]);
  const [registryErrors, setRegistryErrors] = useState<RegistryError[]>([]);
  const [graphs, setGraphs] = useState<string[]>([]);
  const [name, setName] = useState<string | null>(null);
  const [graph, setGraph] = useState<GraphFile>(EMPTY);
  const [saved, setSaved] = useState(JSON.stringify(EMPTY)); // last loaded/saved content
  const [issues, setIssues] = useState<IssueView[]>([]);
  const [selection, setSelection] = useState<Selection>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [revalidate, setRevalidate] = useState(0);
  const rf = useRef<ReactFlowInstance<NodeBoxNode, Edge>>();

  const dirty = name !== null && JSON.stringify(graph) !== saved;
  const live = useRef({ name, dirty, saved }); // read by the WebSocket handler
  live.current = { name, dirty, saved };

  const fns = useMemo(() => Object.fromEntries(functions.map((f) => [f.ref, f])), [functions]);

  const refreshFunctions = useCallback(async () => {
    const r = await api.functions();
    setFunctions(r.functions);
    setRegistryErrors(r.errors);
  }, []);
  const refreshGraphs = useCallback(async () => setGraphs(await api.listGraphs()), []);

  const open = useCallback(async (n: string) => {
    const r = await api.getGraph(n);
    setName(n);
    setGraph(r.graph);
    setSaved(JSON.stringify(r.graph));
    setIssues(r.issues);
    setSelection(null);
    setNotice(null);
  }, []);

  useEffect(() => {
    (async () => {
      await refreshFunctions();
      const list = await api.listGraphs();
      setGraphs(list);
      if (list[0]) await open(list[0]);
    })().catch(console.error);
  }, [refreshFunctions, open]);

  useEffect(
    () =>
      connectEvents((ev) => {
        if (ev.type === "registry_changed") {
          refreshFunctions().catch(console.error);
          setRevalidate((v) => v + 1);
        } else if (ev.type === "graph_changed") {
          refreshGraphs().catch(console.error);
          const cur = live.current;
          if (ev.name !== cur.name) return;
          api.getGraph(ev.name).then(
            (r) => {
              if (JSON.stringify(r.graph) === cur.saved) return; // our own save echoing back
              if (cur.dirty) setNotice("This graph changed on disk.");
              else open(ev.name).catch(console.error);
            },
            () => setNotice("This graph was deleted on disk."),
          );
        }
      }),
    [refreshFunctions, refreshGraphs, open],
  );

  // Every change → debounced validation; stale responses are dropped.
  const seq = useRef(0);
  useEffect(() => {
    if (name === null) return;
    const mine = ++seq.current;
    const t = setTimeout(() => {
      api.validate(graph).then((r) => mine === seq.current && setIssues(r.issues), console.error);
    }, 300);
    return () => clearTimeout(t);
  }, [graph, name, revalidate]);

  // Structure → layout; only recomputed when the graph or the registry changes.
  const flow = useMemo(() => {
    const { nodes, edges } = toFlow(graph, fns);
    return { nodes: layout(nodes, edges), edges };
  }, [graph, fns]);

  const nodes: NodeBoxNode[] = useMemo(() => {
    const count = new Map<string, number>();
    for (const i of issues) if (i.node) count.set(i.node, (count.get(i.node) ?? 0) + 1);
    return flow.nodes.map((n) => {
      const used = flow.edges.filter((e) => e.source === n.id).map((e) => e.data!.exit);
      const members = fns[n.data.fn]?.members ?? n.data.members;
      return {
        ...n,
        type: "fn" as const,
        selected: selection?.kind === "node" && selection.id === n.id,
        data: {
          ...n.data,
          members,
          subtitle: short(n.data.fn),
          issues: count.get(n.id) ?? 0,
          exits: [...new Set([...members, ...used.filter(Boolean)])],
        },
      };
    });
  }, [flow, fns, issues, selection]);

  const edges: Edge[] = useMemo(() => {
    const bad = new Set(issues.flatMap((i) => (i.edge ? [`${i.edge[0]}->${i.edge[1]}`] : [])));
    return flow.edges.map((e) => {
      const selected = selection?.kind === "edge" && selection.id === e.id;
      const color = selected ? "#0972d3" : bad.has(`${e.source}->${e.target}`) ? "#d13212" : "#8d99a8";
      return {
        ...e,
        type: "smoothstep",
        ...(e.data?.back ? { targetHandle: BACK_HANDLE } : {}),
        pathOptions: { offset: 28, borderRadius: 8 },
        selected,
        markerEnd: { type: MarkerType.ArrowClosed, color, width: 16, height: 16 },
        style: { stroke: color, strokeWidth: selected ? 2 : 1.5, strokeDasharray: e.data?.back ? "6 4" : undefined },
      };
    });
  }, [flow, issues, selection]);

  // Fit the view when a graph opens or nodes are added/removed.
  const nodeCount = flow.nodes.length;
  useEffect(() => {
    const t = setTimeout(() => rf.current?.fitView({ maxZoom: 1, padding: 0.2, duration: 200 }), 50);
    return () => clearTimeout(t);
  }, [name, nodeCount]);

  const add = (f: FunctionView) => {
    const [g, id] = addNode(graph, f);
    setGraph(g);
    setSelection({ kind: "node", id });
  };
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
  const save = async () => {
    if (name === null) return;
    const before = saved;
    setSaved(JSON.stringify(graph)); // set first so the graph_changed echo is recognised
    setNotice(null);
    try {
      setIssues((await api.putGraph(name, graph)).issues);
    } catch (e) {
      setSaved(before);
      throw e;
    }
  };
  const create = async (initial: GraphFile) => {
    const n = askName("Graph name:");
    if (!n) return;
    if (graphs.includes(n) && !window.confirm(`Overwrite ${n}?`)) return;
    await api.putGraph(n, initial);
    await refreshGraphs();
    await open(n);
  };
  const remove = async () => {
    if (name === null || !window.confirm(`Delete graph ${name}? This removes ${name}.yaml.`)) return;
    await api.deleteGraph(name);
    const list = await api.listGraphs();
    setGraphs(list);
    setName(null);
    setGraph(EMPTY);
    setSaved(JSON.stringify(EMPTY));
    setIssues([]);
    if (list[0]) await open(list[0]);
  };
  const fail = (e: unknown) => window.alert(`Request failed: ${e}`);

  const valid = name !== null && issues.length === 0;
  return (
    <div className="app">
      <header className="topbar">
        <span className="brand">vgraph</span>
        <GraphList
          graphs={graphs}
          current={name}
          dirty={dirty}
          onOpen={(n) => confirmDiscard() && open(n).catch(fail)}
          onNew={() => confirmDiscard() && create(EMPTY).catch(fail)}
          onSave={() => save().catch(fail)}
          onDuplicate={() => create(graph).catch(fail)}
          onDelete={() => remove().catch(fail)}
        />
        {notice && (
          <span className="notice" role="status">
            {notice}
            {name && (
              <button className="link" onClick={() => confirmDiscard() && open(name).catch(fail)}>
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
        {/* Task 14 wires the run dialog to this button. */}
        <button className="primary" disabled={!valid} title={valid ? "Run" : "Fix all issues to run"}>
          ▶ Run
        </button>
      </header>
      <div className="body">
        <Palette functions={functions} errors={registryErrors} onAdd={name === null ? null : add} />
        <main className="main">
          <Canvas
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
          {name !== null && <IssueList issues={issues} onPick={pick} />}
        </main>
      </div>
    </div>
  );
}
