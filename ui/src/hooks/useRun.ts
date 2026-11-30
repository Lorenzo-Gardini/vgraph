import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { RunSnapshot, RunSummary, ServerEvent } from "../api/types";
import { applyEvent, bufferEarly, emptyRun, fromSnapshot, type RunView } from "../logic/run";

const KEEP = 20; // runs whose early events are buffered (the server's history size)
const KEEP_EVENTS = 200; // per run: a run nobody displays must not grow the buffer forever

/** The run on display for `graph`: start, stop, pick from history, follow live events. */
export function useRun(graph: string | null) {
  const [run, setRun] = useState<RunView | null>(null);
  const [history, setHistory] = useState<RunSummary[]>([]);
  const shown = useRef<string | null>(null);
  const graphRef = useRef(graph);
  graphRef.current = graph;
  // Events of runs not on display yet: the WebSocket can beat the POST response.
  const early = useRef(new Map<string, ServerEvent[]>());

  const display = (v: RunView | null) => {
    shown.current = v?.runId ?? null;
    setRun(v);
  };

  const refreshHistory = useCallback(() => {
    const g = graphRef.current;
    if (g === null) return setHistory([]);
    api.listRuns(g).then((r) => graphRef.current === g && setHistory(r), console.error);
  }, []);

  useEffect(() => {
    display(null);
    early.current.clear();
    refreshHistory();
  }, [graph, refreshHistory]);

  const onEvent = useCallback(
    (ev: ServerEvent) => {
      if (!("run_id" in ev) || ev.graph !== graphRef.current) return;
      if (ev.type === "run") refreshHistory();
      if (ev.run_id === shown.current) return setRun((v) => v && applyEvent(v, ev));
      bufferEarly(early.current, ev.run_id, ev, KEEP, KEEP_EVENTS);
    },
    [refreshHistory],
  );

  /** Rejects with ApiError (409 issues, 422 input errors) so the dialog can show them. */
  const start = async (inputs: string) => {
    if (graph === null) return;
    const { run_id } = await api.startRun(graph, inputs);
    const evs = early.current.get(run_id) ?? [];
    early.current.delete(run_id);
    display(evs.reduce(applyEvent, emptyRun(run_id, graph)));
    refreshHistory();
  };

  const show = useCallback(async (runId: string) => {
    early.current.delete(runId);
    shown.current = null; // buffer the run's events while the GET is in flight
    let snap: RunSnapshot;
    try {
      snap = await api.getRun(runId);
    } catch (e) {
      display(null); // never leave the old run on screen without its live events
      throw e;
    }
    if (snap.graph !== graphRef.current) return;
    // shortcut: fromSnapshot cannot represent pass resets that happened before show(), so a reset node keeps its previous execution's colour until its next event; cosmetic and transient
    const evs = early.current.get(runId) ?? [];
    early.current.delete(runId);
    display(evs.reduce(applyEvent, fromSnapshot(snap)));
  }, []);

  /** After a reconnection: events were missed, so reload history and the run on display (gone after a server restart). */
  const resync = useCallback(() => {
    refreshHistory();
    if (shown.current !== null) show(shown.current).catch(console.error);
  }, [refreshHistory, show]);

  const stop = () => run && api.stopRun(run.runId).catch(console.error);

  return { run, history, start, show, stop, close: () => display(null), onEvent, resync };
}
