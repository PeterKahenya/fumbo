import { z } from "zod";
import { id } from "./common";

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
