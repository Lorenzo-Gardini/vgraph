import { describe, expect, it } from "vitest";
import type { ExecutionView, GraphFile, ServerEvent, Status } from "../api/types";
import { toFlow } from "./graphModel";
import { applyEvent, bufferEarly, duration, emptyRun, fromSnapshot, nodeStatus } from "./run";
import { buildView } from "./view";

const ex = (node: string, number: number, status: Status, extra: Partial<ExecutionView> = {}): ExecutionView => ({
  node,
  number,
  status,
  inputs: {},
  outputs: {},
  error: null,
  traceback: null,
  skip_reason: null,
  branch_exit: null,
  started_at: "2026-11-30T10:00:00.000000+00:00",
  ended_at: status === "running" ? null : "2026-11-30T10:00:00.500000+00:00",
  ...extra,
});
const node = (e: ExecutionView, run_id = "r1"): ServerEvent => ({ type: "node", run_id, graph: "g", execution: e });

describe("run view", () => {
  it("follows node, pass and run events of its own run only", () => {
    let v = emptyRun("r1", "g");
    v = applyEvent(v, node(ex("download", 1, "running")));
    expect(nodeStatus(v, "download")).toBe("running");
    expect(nodeStatus(v, "publish")).toBe("pending");
    v = applyEvent(v, node(ex("download", 1, "ok")));
    v = applyEvent(v, node(ex("download", 9, "failed"), "other"));
    expect(nodeStatus(v, "download")).toBe("ok");
    v = applyEvent(v, { type: "pass", run_id: "r1", graph: "g", target: "download", reset: ["download"] });
    expect(nodeStatus(v, "download")).toBe("pending");
    v = applyEvent(v, node(ex("download", 2, "running")));
    expect(nodeStatus(v, "download")).toBe("running");
    expect(v.executions.download!.map((e) => e.number)).toEqual([1, 2]);
    v = applyEvent(v, { type: "run", run_id: "r1", graph: "g", status: "ok" });
    expect(v.status).toBe("ok");
  });

  it("never lets a stale running event overwrite a finished execution", () => {
    let v = applyEvent(emptyRun("r1", "g"), node(ex("a", 1, "ok")));
    v = applyEvent(v, node(ex("a", 1, "running")));
    expect(nodeStatus(v, "a")).toBe("ok");
  });

  it("replays a snapshot with the latest execution per node", () => {
    const v = fromSnapshot({
      run_id: "r1",
      graph: "g",
      status: "failed",
      started_at: "2026-11-30T10:00:00+00:00",
      executions: { a: [ex("a", 1, "ok"), ex("a", 2, "failed")], b: [ex("b", 1, "skipped")] },
    });
    expect([nodeStatus(v, "a"), nodeStatus(v, "b"), nodeStatus(v, "c")]).toEqual(["failed", "skipped", "pending"]);
  });

  it("formats durations", () => {
    expect(duration(ex("a", 1, "ok"))).toBe("500 ms");
    expect(duration(ex("a", 1, "ok", { ended_at: "2026-11-30T10:00:01.250000+00:00" }))).toBe("1.25 s");
    expect(duration(ex("a", 1, "running"))).toBeNull();
  });

  it("colours nodes and emphasises taken edges", () => {
    const g: GraphFile = {
      vgraph: 1,
      nodes: {
        fmt: { fn: "m:fmt", next: { CSV: "csv", JSON: "json" } },
        csv: { fn: "m:csv", next: ["merge"] },
        json: { fn: "m:json", next: ["merge"] },
        merge: { fn: "m:merge", next: [] },
      },
    };
    const v = fromSnapshot({
      run_id: "r1",
      graph: "g",
      status: "ok",
      started_at: "2026-11-30T10:00:00+00:00",
      executions: {
        fmt: [ex("fmt", 1, "ok", { branch_exit: "CSV" })],
        csv: [ex("csv", 1, "failed")],
        json: [ex("json", 1, "skipped")],
        merge: [ex("merge", 1, "ok")],
      },
    });
    const { nodes, edges } = buildView(toFlow(g, {}), {}, [], null, v);
    expect(Object.fromEntries(nodes.map((n) => [n.id, n.data.status]))).toEqual({
      fmt: "ok",
      csv: "failed",
      json: "skipped",
      merge: "ok",
    });
    const width = Object.fromEntries(edges.map((e) => [e.id, e.style!.strokeWidth]));
    expect(width).toEqual({ "fmt->csv:CSV": 2, "fmt->json:JSON": 1.5, "csv->merge:": 2, "json->merge:": 1.5 });
    expect(buildView(toFlow(g, {}), {}, [], null).nodes[0]!.data.status).toBeUndefined();
  });
});

describe("early-event buffer", () => {
  it("keeps the newest events of the newest runs", () => {
    const buf = new Map<string, ServerEvent[]>();
    for (let i = 1; i <= 5; i++) bufferEarly(buf, "r1", node(ex("n", i, "ok")), 2, 3);
    expect(buf.get("r1")!.map((e) => e.type === "node" && e.execution.number)).toEqual([3, 4, 5]);
    bufferEarly(buf, "r2", node(ex("n", 1, "ok"), "r2"), 2, 3);
    bufferEarly(buf, "r3", node(ex("n", 1, "ok"), "r3"), 2, 3);
    expect([...buf.keys()]).toEqual(["r2", "r3"]);
  });
});
