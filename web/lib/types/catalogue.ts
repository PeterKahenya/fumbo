import { z } from "zod";
import { id, moment } from "./common";
import { runName } from "./runs";
import { visibility } from "./settings";

export const tableRef = z.object({ id, title: z.string() });

/** What a column holds and how it's written. */
export const column = z.object({
  id,
  title: z.string(),
  description: z.string(),
  type: z.string(),
  format: z.string().nullable(),
  decimals: z.number().nullable(),
  is_key: z.boolean(),
  is_required: z.boolean(),
  refers_to: tableRef.nullable(),
});

export type TableRef = z.infer<typeof tableRef>;
export type Column = z.infer<typeof column>;

/** A table, as the catalogue shows it. */
export const tableSummary = tableRef.extend({
  description: z.string(),
  /** Who can see it; only admins are told. */
  visibility: visibility.nullable(),
  filled_by: z.array(z.object({ id, name: z.string() })),
  column_count: z.number(),
  row_count: z.number(),
  row_count_is_estimate: z.boolean(),
  last_changed_at: moment,
});

export const tableList = z.object({ tables: z.array(tableSummary) });

export const relatedTable = tableRef.extend({
  description: z.string(),
  direction: z.enum(["refers_to", "referred_by"]),
  column_title: z.string(),
});

export const table = tableSummary.extend({
  columns: z.array(column),
  related: z.array(relatedTable),
});

/** What one run did to a table. */
export const tableRun = z.object({
  run: runName,
  at: moment,
  changes: z.array(z.object({ kind: z.string(), column_title: z.string().nullable() })),
  inserted: z.number(),
  updated: z.number(),
  deleted: z.number(),
  is_undone: z.boolean(),
});

export const tableHistory = z.object({
  runs: z.array(tableRun),
  /** Which run added each column. */
  columns: z.array(z.object({ column_id: id, run: runName, at: moment })),
});

export type TableSummary = z.infer<typeof tableSummary>;
export type Table = z.infer<typeof table>;
export type TableRun = z.infer<typeof tableRun>;
export type TableHistory = z.infer<typeof tableHistory>;
