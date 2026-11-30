import { afterEach, describe, expect, it, vi } from "vitest";
import { connectEvents } from "./client";

class FakeSocket {
  static all: FakeSocket[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((m: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(public url: string) {
    FakeSocket.all.push(this);
  }
  close() {
    this.onclose?.();
  }
}

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  FakeSocket.all = [];
});

describe("connectEvents", () => {
  it("reconnects after a drop and reports every reopen, not the first open", () => {
    vi.useFakeTimers();
    vi.stubGlobal("location", { protocol: "http:", host: "127.0.0.1:8765" });
    vi.stubGlobal("WebSocket", FakeSocket);
    const reopened = vi.fn();
    const stop = connectEvents(() => {}, reopened);
    FakeSocket.all[0]!.onopen?.();
    expect(reopened).not.toHaveBeenCalled();
    FakeSocket.all[0]!.onclose?.();
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.all).toHaveLength(2);
    FakeSocket.all[1]!.onopen?.();
    expect(reopened).toHaveBeenCalledTimes(1);
    stop();
    vi.advanceTimersByTime(5000);
    expect(FakeSocket.all).toHaveLength(2);
  });
});
