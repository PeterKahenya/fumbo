/** What charts, tables and figures show (architecture §6.4). The service has the same shapes. */
import { z } from "zod";
import { id } from "./common";

export const MAX_LINES = 8;
export const GRID_COLUMNS = 12;

const position = z.number().int().min(0);

const selected = z
  .strictObject({
    column_id: id.nullish(),
    agg: z.enum(["count", "sum", "avg", "min", "max"]).nullish(),
    bucket: z.enum(["day", "week", "month", "quarter", "year"]).nullish(),
  })
  .refine((column) => column.column_id || column.agg === "count")
  .refine((column) => !(column.agg && column.bucket));

const filter = z.strictObject({
  column_id: id,
  op: z.enum(["=", "!=", "<", "<=", ">", ">=", "in", "contains", "is_empty", "is_not_empty"]),
  value: z.unknown(),
});

/** A question about one table. */
export const query = z
  .strictObject({
    table_id: id,
    select: z.array(selected).min(1).max(20),
    filters: z.array(filter).max(20).default([]),
    order_by: z
      .array(z.strictObject({ position, descending: z.boolean().default(false) }))
      .max(20)
      .default([]),
    limit: z.number().int().min(1).max(2_000).default(500),
  })
  .refine((asked) => asked.order_by.every((order) => order.position < asked.select.length));

/** A question that took SQL to ask. It's never shown. */
const sqlQuery = z.strictObject({
  sql: z.string().min(1),
  table_ids: z.array(id),
  titles: z.array(z.string().nullable()).min(1),
});

const question = z.union([query, sqlQuery]);
const widthOf = (asked: z.infer<typeof question>): number =>
  "sql" in asked ? asked.titles.length : asked.select.length;

export const chartSpec = z
  .strictObject({
    kind: z.literal("chart"),
    chart: z.enum(["line", "area", "bar", "scatter", "heatmap"]),
    query: question,
    x: position,
    y: z.array(position).min(1).max(MAX_LINES),
    series: position.nullish(),
  })
  .refine((spec) =>
    [spec.x, ...spec.y, spec.series ?? 0].every((place) => place < widthOf(spec.query)),
  )
  .refine((spec) => {
    const hasSeries = typeof spec.series === "number";
    if (spec.chart === "heatmap") return hasSeries && spec.y.length === 1;
    return !hasSeries || spec.y.length === 1;
  });

export const statSpec = z
  .strictObject({
    kind: z.literal("stat"),
    query: question,
    value: position,
    time: position.nullish(),
    context: z.string().default(""),
  })
  .refine((spec) => [spec.value, spec.time ?? 0].every((place) => place < widthOf(spec.query)));

export const tableSpec = z.strictObject({ kind: z.literal("table"), query: question });
const rawRowsSpec = z.strictObject({ kind: z.literal("raw_rows"), table_id: id });
const textSpec = z.strictObject({ kind: z.literal("text"), text: z.string().trim().min(1) });

export const widgetSpec = z.union([chartSpec, statSpec, tableSpec, rawRowsSpec, textSpec]);

/** What a column of a result holds and how it's written. */
export const resultColumn = z.object({
  title: z.string(),
  type: z.string(),
  format: z.string().nullable(),
  decimals: z.number().nullable(),
});

export const queryResult = z.object({
  columns: z.array(resultColumn),
  rows: z.array(z.array(z.unknown())),
  is_cut_short: z.boolean(),
});

/** Where a widget is on its dashboard, in columns and rows of the grid. */
export const place = z.object({ x: position, y: position, w: z.number(), h: z.number() });

export type Query = z.input<typeof query>;
export type ChartSpec = z.infer<typeof chartSpec>;
export type ChartKind = ChartSpec["chart"];
export type StatSpec = z.infer<typeof statSpec>;
export type WidgetSpec = z.infer<typeof widgetSpec>;
export type ResultColumn = z.infer<typeof resultColumn>;
export type QueryResult = z.infer<typeof queryResult>;
export type Place = z.infer<typeof place>;
