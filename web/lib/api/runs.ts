import { runRows, type StoredRows } from "@/lib/types/data";
import {
  run,
  runEventList,
  runList,
  type Run,
  type RunEvent,
  type RunList,
  type RunStatus,
} from "@/lib/types/runs";
import { request } from "./client";

const PAGE_RUNS = 30;
const ROWS_PER_TABLE = 5;

type RunFilter = {
  taskId?: string;
  statuses?: readonly RunStatus[];
  /** The last run of the page before. */
  before?: string;
  limit?: number;
};

export const getRuns = ({
  taskId,
  statuses,
  before,
  limit = PAGE_RUNS,
}: RunFilter = {}): Promise<RunList> =>
  request(runList, {
    url: "/runs",
    params: { task_id: taskId, status: statuses, before, limit },
  });

export const getRun = (id: string): Promise<Run> => request(run, { url: `/runs/${id}` });

/** Read a run's log to its end so far. */
export async function getRunEvents(id: string): Promise<RunEvent[]> {
  const events: RunEvent[] = [];
  let after: number | null = 0;
  while (after !== null) {
    const page: { events: RunEvent[]; next: number | null } = await request(runEventList, {
      url: `/runs/${id}/events`,
      params: { after },
    });
    events.push(...page.events);
    after = page.next;
  }
  return events;
}

export const cancelRun = (id: string): Promise<Run> =>
  request(run, { method: "post", url: `/runs/${id}/cancel` });

export const rerun = (id: string): Promise<Run> =>
  request(run, { method: "post", url: `/runs/${id}/rerun` });

/** Return the latest rows a run stored, by table. */
export const getStoredRows = async (id: string): Promise<StoredRows[]> =>
  (await request(runRows, { url: `/runs/${id}/rows`, params: { limit: ROWS_PER_TABLE } })).tables;

/** The address that downloads exactly what a run read. */
export const snapshotUrl = (sourceId: string): string => `/api/sources/${sourceId}/snapshot`;

/** The address a run's events are streamed from. */
export const streamUrl = (id: string): string => `/api/runs/${id}/stream`;
