/** Runs in plain words. */

import type { ListedRun, Run, RunName, RunStatus, RunSummary, RunTrigger } from "@/lib/types/runs";
import { countOf, formatNumber } from "./format";

/** The states of a run, in exactly these words. */
export const STATUS_NAMES: Record<RunStatus, string> = {
  queued: "Waiting to start",
  running: "Running",
  awaiting_approval: "Waiting for approval",
  completed: "Completed",
  failed: "Failed",
  rolled_back: "Rolled back",
  cancelled: "Cancelled",
};

export const TRIGGER_NAMES: Record<RunTrigger, string> = {
  one_off: "Once",
  recurring: "Schedule",
  file_arrival: "File arrived",
  rerun: "Re-run",
};

/** Whether a run is still going, or waiting to. */
export const isActive = (status: RunStatus): boolean =>
  status === "queued" || status === "running" || status === "awaiting_approval";

export const runTitle = ({ task, number }: RunName): string => `${task.name} #${number}`;

/** Say in a line how much a run changed. */
export function changesInWords({
  inserted,
  updated,
  deleted,
  already_stored,
  structure,
}: ListedRun["changes"]): string {
  const changes = [
    inserted && `+${countOf(inserted, "row")}`,
    updated && `${formatNumber(updated)} updated`,
    deleted && `${formatNumber(deleted)} deleted`,
    structure && `${countOf(structure, "change")} to ${structure === 1 ? "a table" : "tables"}`,
  ].filter(Boolean);
  if (changes.length) return changes.join(" · ");
  return already_stored
    ? `Nothing new, ${formatNumber(already_stored)} already stored`
    : "Nothing stored";
}

/** Return how long a run took, or has taken so far, or null if it hasn't started. */
export function tookSeconds(
  { started_at, finished_at }: Pick<RunSummary, "started_at" | "finished_at">,
  now: Date = new Date(),
): number | null {
  if (!started_at) return null;
  const end = finished_at ? new Date(finished_at) : now;
  return Math.max(0, (end.getTime() - new Date(started_at).getTime()) / 1_000);
}

/** Say what started a run. */
export function triggerInWords(run: Run): string {
  const by = run.triggered_by ? ` by ${run.triggered_by}` : "";
  if (run.trigger === "rerun")
    return `Re-run${run.rerun_of ? ` of #${run.rerun_of.number}` : ""}${by}`;
  if (run.trigger === "recurring") return "Started by the schedule";
  if (run.trigger === "file_arrival") return `Started when ${run.trigger_file ?? "a file"} arrived`;
  return by ? `Started${by}` : "Started once";
}
