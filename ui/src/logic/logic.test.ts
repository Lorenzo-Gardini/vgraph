import { describe, expect, it } from "vitest";
import type { GraphFile } from "../api/types";
import type { FunctionView } from "../api/types";
import {
  addEdge,
  addNode,
  backEdges,
  fromFlow,
  newNodeId,
  pairs,
  removeEdge,
  removeNode,
  toFlow,
} from "./graphModel";
import { layout } from "./layout";
import { STATUS_COLOR } from "./status";

const ingest: GraphFile = {
  vgraph: 1,
  nodes: {
    read_input: { fn: "flows.ingest:read_input", next: ["by_format"] },
    by_format: { fn: "flows.ingest:by_format", next: { CSV: "parse_csv", JSON: "parse_json" } },
    parse_csv: { fn: "flows.ingest:parse_csv", next: ["merge"] },
    parse_json: { fn: "flows.ingest:parse_json", next: ["merge"] },
    merge: { fn: "flows.ingest:merge", next: [] },
  },
};
const retry: GraphFile = {
  vgraph: 1,
  nodes: {
    download: { fn: "flows.retry:download", next: ["evaluate"] },
    evaluate: { fn: "flows.retry:evaluate", next: ["check"] },
    check: { fn: "flows.retry:check", next: { RETRY: "download", DONE: "publish" } },
    publish: { fn: "flows.retry:publish", next: [] },
  },
};

describe("logic", () => {
  it("uses the exact status colours", () => {
    expect(STATUS_COLOR).toEqual({
      pending: "#E5E7EB",
      running: "#2563EB",
      ok: "#16A34A",
      failed: "#DC2626",
      skipped: "#6B7280",
    });
  });

  it("numbers duplicate node ids", () => {
    expect(newNodeId("parse", new Set(["parse", "parse_2"]))).toBe("parse_3");
    expect(newNodeId("parse", new Set())).toBe("parse");
  });

  it("round-trips the ingest graph", () => {
    const { nodes, edges } = toFlow(ingest, {});
    expect(fromFlow(nodes, edges)).toEqual(ingest);
    expect(edges.find((e) => e.id === "by_format->parse_csv:CSV")?.sourceHandle).toBe("CSV");
    expect(edges.find((e) => e.id === "read_input->by_format:")).toBeDefined();
  });

  it("finds the retry back edge", () => {
    expect(backEdges(retry)).toEqual(new Set(["check->download:RETRY"]));
    expect(backEdges(ingest).size).toBe(0);
  });

  it("closes a branch-first loop at the branch exit", () => {
    const loop: GraphFile = {
      vgraph: 1,
      nodes: { a: { fn: "m:a", next: { X: "b" } }, b: { fn: "m:b", next: ["a"] } },
    };
    expect(backEdges(loop)).toEqual(new Set(["a->b:X"]));
  });

  it("dedupes repeated next targets", () => {
    const dup: GraphFile = {
      vgraph: 1,
      nodes: { a: { fn: "m:a", next: ["b", "b"] }, b: { fn: "m:b", next: ["a", "a"] } },
    };
    expect(pairs(dup.nodes.a!)).toEqual([["b", ""]]);
    const { edges } = toFlow(dup, {});
    expect(edges.map((e) => e.id)).toEqual(["a->b:", "b->a:"]);
    expect(backEdges(dup)).toEqual(new Set(["b->a:"]));
  });

  it("edits graphs without mutating the input", () => {
    const fn = { ref: "flows.ingest:by_format", name: "by_format", kind: "branch" } as FunctionView;
    const [g1, id] = addNode(ingest, fn);
    expect(id).toBe("by_format_2");
    expect(g1.nodes.by_format_2).toEqual({ fn: fn.ref, next: {} });
    expect(ingest.nodes.by_format_2).toBeUndefined();
    const g2 = addEdge(addEdge(g1, "by_format_2", "merge", "CSV"), "by_format_2", "parse_csv", "CSV");
    expect(g2.nodes.by_format_2!.next).toEqual({ CSV: "parse_csv" });
    expect(addEdge(ingest, "merge", "read_input", "").nodes.merge!.next).toEqual(["read_input"]);
    expect(addEdge(ingest, "parse_csv", "merge", "").nodes.parse_csv!.next).toEqual(["merge"]);
    expect(removeEdge(ingest, "by_format", "parse_csv", "CSV").nodes.by_format!.next).toEqual({
      JSON: "parse_json",
    });
    const g3 = removeNode(ingest, "merge");
    expect(Object.keys(g3.nodes)).not.toContain("merge");
    expect(g3.nodes.parse_csv!.next).toEqual([]);
    expect(ingest.nodes.parse_csv!.next).toEqual(["merge"]);
  });

  it("lays out top to bottom ignoring back edges", () => {
    const ing = toFlow(ingest, {});
    const pos = Object.fromEntries(layout(ing.nodes, ing.edges).map((n) => [n.id, n.position]));
    expect(pos.merge!.y).toBeGreaterThan(pos.parse_csv!.y);
    const r = toFlow(retry, {});
    const rp = Object.fromEntries(layout(r.nodes, r.edges).map((n) => [n.id, n.position]));
    expect(rp.download!.y).toBeLessThan(rp.check!.y);
  });
});
