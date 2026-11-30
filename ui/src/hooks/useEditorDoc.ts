import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import type { FunctionView, GraphFile, IssueView, RegistryError, ServerEvent } from "../api/types";

const NAME = /^[A-Za-z0-9_-]+$/;
export const EMPTY: GraphFile = { vgraph: 1, nodes: {} };

function askName(message: string, initial = ""): string | null {
  const name = window.prompt(message, initial)?.trim();
  if (!name) return null;
  if (NAME.test(name)) return name;
  window.alert("Graph names may only contain letters, digits, '_' and '-'.");
  return null;
}

/** The open graph file: loading, saving, live validation and reactions to server events. */
export function useEditorDoc() {
  const [functions, setFunctions] = useState<FunctionView[]>([]);
  const [registryErrors, setRegistryErrors] = useState<RegistryError[]>([]);
  const [graphs, setGraphs] = useState<string[]>([]);
  const [name, setName] = useState<string | null>(null);
  const [graph, setGraph] = useState<GraphFile>(EMPTY);
  const [saved, setSaved] = useState(JSON.stringify(EMPTY)); // last loaded/saved content
  const [issues, setIssues] = useState<IssueView[]>([]);
  const [skeleton, setSkeleton] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [revalidate, setRevalidate] = useState(0);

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
    setSkeleton(r.skeleton);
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

  useEffect(() => {
    if (!dirty) return;
    const guard = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = ""; // older Safari only prompts with returnValue set
    };
    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [dirty]);

  const onEvent = useCallback(
    (ev: ServerEvent) => {
      if (ev.type === "registry_changed") {
        refreshFunctions().catch(console.error);
        setRevalidate((v) => v + 1);
      } else if (ev.type === "graph_changed") {
        refreshGraphs().catch(console.error);
        if (ev.name !== live.current.name) return;
        // Read live.current only once the GET is back: an edit or save made meanwhile counts.
        api.getGraph(ev.name).then(
          (r) => {
            const cur = live.current;
            if (cur.name !== ev.name) return;
            if (JSON.stringify(r.graph) === cur.saved) return; // our own save echoing back
            if (cur.dirty) setNotice("This graph changed on disk.");
            else open(ev.name).catch(console.error);
          },
          () => live.current.name === ev.name && setNotice("This graph was deleted on disk."),
        );
      }
    },
    [refreshFunctions, refreshGraphs, open],
  );

  /** After a reconnection: events were missed (or the server restarted), so reload everything. */
  const resync = useCallback(() => {
    onEvent({ type: "registry_changed" });
    const n = live.current.name;
    if (n === null) refreshGraphs().catch(console.error);
    else onEvent({ type: "graph_changed", name: n }); // also refreshes the graph list
  }, [onEvent, refreshGraphs]);

  // Every change → debounced validation; stale responses are dropped.
  const seq = useRef(0);
  useEffect(() => {
    if (name === null) return;
    const mine = ++seq.current;
    const t = setTimeout(() => {
      api.validate(graph).then((r) => {
        if (mine !== seq.current) return;
        setIssues(r.issues);
        setSkeleton(r.skeleton);
      }, console.error);
    }, 300);
    return () => clearTimeout(t);
  }, [graph, name, revalidate]);

  const save = async () => {
    if (name === null) return;
    const before = saved;
    setSaved(JSON.stringify(graph)); // set first so the graph_changed echo is recognised
    setNotice(null);
    try {
      const r = await api.putGraph(name, graph);
      setIssues(r.issues);
      setSkeleton(r.skeleton);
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
    setSkeleton("");
    if (list[0]) await open(list[0]);
  };

  return {
    functions,
    registryErrors,
    fns,
    graphs,
    name,
    graph,
    setGraph,
    dirty,
    issues,
    skeleton,
    notice,
    open,
    save,
    create,
    remove,
    onEvent,
    resync,
  };
}
