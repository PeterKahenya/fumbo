import { z } from "zod";
import { column, tableRef } from "./catalogue";

/** A stored row, its values in the order of the columns. */
export const dataRow = z.object({ id: z.number(), values: z.array(z.unknown()) });

/** The latest rows a run stored in one table. */
export const storedRows = tableRef.extend({ columns: z.array(column), rows: z.array(dataRow) });

export const runRows = z.object({ tables: z.array(storedRows) });

export type DataRow = z.infer<typeof dataRow>;
export type StoredRows = z.infer<typeof storedRows>;
