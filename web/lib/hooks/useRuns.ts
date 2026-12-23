"use client";

import useSWR from "swr";
import { getRun, getRunEvents, getRuns, getStoredRows } from "@/lib/api/runs";
import type { RunStatus } from "@/lib/types/runs";
import { usePages } from "./usePages";

const REFRESH_MS = 10_000;
const TASK_RUNS = 12;

/** Every run with one of these statuses, newest first. */
export const useRuns = (statuses: readonly RunStatus[]) =>
  usePages(["/runs", statuses.join()], (before?: string) => getRuns({ statuses, before }), {
    refreshInterval: REFRESH_MS,
  });

/** A task's latest runs, enough for its page. */
export const useTaskRuns = (taskId: string) =>
  useSWR(["/runs", { taskId }], () => getRuns({ taskId, limit: TASK_RUNS }), {
    refreshInterval: REFRESH_MS,
  });

/** How many runs have each status. */
export const useRunCounts = () =>
  useSWR("/runs/counts", async () => (await getRuns({ limit: 1 })).counts, {
    refreshInterval: REFRESH_MS,
  });

export const useRun = (id: string) => useSWR(["/runs", id], () => getRun(id));

/** The whole log of a run that has ended. */
export const useRunEvents = (id: string) => useSWR(["/runs/events", id], () => getRunEvents(id));

/** The latest rows a run stored, read again each time `stored` grows. */
export const useStoredRows = (id: string, stored: number) =>
  useSWR(["/runs/rows", id, stored], () => getStoredRows(id), { keepPreviousData: true });
