import { describe, expect, it } from "vitest";
import type { GraphFile } from "../api/types";
import { backEdges, fromFlow, newNodeId, toFlow } from "./graphModel";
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

  it("lays out top to bottom ignoring back edges", () => {
    const ing = toFlow(ingest, {});
    const pos = Object.fromEntries(layout(ing.nodes, ing.edges).map((n) => [n.id, n.position]));
    expect(pos.merge!.y).toBeGreaterThan(pos.parse_csv!.y);
    const r = toFlow(retry, {});
    const rp = Object.fromEntries(layout(r.nodes, r.edges).map((n) => [n.id, n.position]));
    expect(rp.download!.y).toBeLessThan(rp.check!.y);
  });
});
