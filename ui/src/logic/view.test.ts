import { describe, expect, it } from "vitest";
import type { FunctionView, GraphFile } from "../api/types";
import { BACK_HANDLE, toFlow } from "./graphModel";
import { buildView } from "./view";

const retry: GraphFile = {
  vgraph: 1,
  nodes: {
    download: { fn: "flows.retry:download", next: ["evaluate"] },
    evaluate: { fn: "flows.retry:evaluate", next: ["check"] },
    check: { fn: "flows.retry:check", next: { RETRY: "download", STALE: "publish" } },
    publish: { fn: "flows.retry:publish", next: [] },
  },
};
const fns = {
  "flows.retry:check": { ref: "flows.retry:check", kind: "branch", params: [], members: ["RETRY", "DONE"] } as Partial<FunctionView> as FunctionView,
};

describe("buildView", () => {
  const flow = toFlow(retry, fns);

  it("decorates nodes with subtitle, issue count, exits and selection", () => {
    const issues = [
      { code: "x", message: "", node: "check", edge: null },
      { code: "y", message: "", node: "check", edge: null },
    ];
    const { nodes } = buildView(flow, fns, issues, { kind: "node", id: "check" });
    const check = nodes.find((n) => n.id === "check")!;
    expect(check.data.subtitle).toBe("retry:check");
    expect(check.data.issues).toBe(2);
    expect(check.data.exits).toEqual(["RETRY", "DONE", "STALE"]); // stale exit still rendered
    expect(check.selected).toBe(true);
    expect(nodes.find((n) => n.id === "download")!.selected).toBe(false);
  });

  it("styles edges: back edges dashed into the side handle, bad red, selected blue", () => {
    const sel = { kind: "edge" as const, id: "download->evaluate:" };
    const issues = [{ code: "x", message: "", node: null, edge: ["check", "publish"] as [string, string] }];
    const { edges } = buildView(flow, fns, issues, sel);
    const by = Object.fromEntries(edges.map((e) => [e.id, e]));
    expect(by["check->download:RETRY"]!.targetHandle).toBe(BACK_HANDLE);
    expect(by["check->download:RETRY"]!.style!.strokeDasharray).toBe("6 4");
    expect(by["check->publish:STALE"]!.style!.stroke).toBe("#d13212");
    expect(by["download->evaluate:"]!.style!.stroke).toBe("#0972d3");
    expect(by["evaluate->check:"]!.style!.stroke).toBe("#8d99a8");
  });
});
