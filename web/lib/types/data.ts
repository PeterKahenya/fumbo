import { z } from "zod";
import { column, tableRef } from "./catalogue";
import { id, moment } from "./common";
import { runName, section } from "./runs";

/** A stored row, its values in the order of the columns. */
export const dataRow = z.object({ id: z.number(), values: z.array(z.unknown()) });

/** The latest rows a run stored in one table. */
export const storedRows = tableRef.extend({ columns: z.array(column), rows: z.array(dataRow) });

export const runRows = z.object({ tables: z.array(storedRows) });

/** Part of a table, the last stored first. */
export const rowPage = z.object({
  columns: z.array(column),
  rows: z.array(dataRow),
  next: z.number().nullable(),
});

/** Where a value came from. */
export const provenance = z.object({
  run: runName,
  stored_at: moment,
  source: z
    .object({ kind: z.enum(["file", "web_page"]), name: z.string(), retrieved_at: moment })
    .nullable(),
  section: section.nullable(),
  is_revised: z.boolean(),
  /** A new value that waits for an admin; only admins are told. */
  pending_revision: z.object({ approval_id: id, value: z.unknown() }).nullable(),
});

export type RowPage = z.infer<typeof rowPage>;
export type Provenance = z.infer<typeof provenance>;
export type DataRow = z.infer<typeof dataRow>;
export type StoredRows = z.infer<typeof storedRows>;
