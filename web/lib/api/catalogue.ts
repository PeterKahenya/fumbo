import {
  table,
  tableHistory,
  tableList,
  type Table,
  type TableHistory,
  type TableSummary,
} from "@/lib/types/catalogue";
import { dashboard, type Dashboard } from "@/lib/types/dashboards";
import type { Visibility } from "@/lib/types/settings";
import { request } from "./client";

type TableFilter = { q?: string; taskId?: string };

/** Return the tables the user may see: those that match, or those a task fills. */
export const getTables = async ({ q, taskId }: TableFilter = {}): Promise<TableSummary[]> =>
  (await request(tableList, { url: "/catalogue", params: { q: q || undefined, task_id: taskId } }))
    .tables;

export const getTable = (id: string): Promise<Table> => request(table, { url: `/catalogue/${id}` });

/** Return the user's own view of a table. The first time, Fumbo picks what is on it. */
export const getTableView = (id: string): Promise<Dashboard> =>
  request(dashboard, { url: `/catalogue/${id}/view` });

export const getTableHistory = (id: string): Promise<TableHistory> =>
  request(tableHistory, { url: `/catalogue/${id}/history` });

export const setVisibility = (id: string, visibility: Visibility): Promise<Table> =>
  request(table, { method: "patch", url: `/catalogue/${id}`, data: { visibility } });
