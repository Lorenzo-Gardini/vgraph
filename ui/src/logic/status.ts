import type { Status } from "../api/types";

export type { Status };
export const STATUS_COLOR: Record<Status, string> = {
  pending: "#E5E7EB",
  running: "#2563EB",
  ok: "#16A34A",
  failed: "#DC2626",
  skipped: "#6B7280",
};
