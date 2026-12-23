import type { Column, Table, TableRun, TableSummary } from "@/lib/types/catalogue";
import type { Query } from "@/lib/types/widgets";
import { countOf, formatNumber } from "./format";
import { describeType, isFigure } from "./values";

/** Say how many rows a table has: "18,204 rows", or "about 2,000,000 rows". */
export const rowsInWords = (
  table: Pick<TableSummary, "row_count" | "row_count_is_estimate">,
): string => `${table.row_count_is_estimate ? "about " : ""}${countOf(table.row_count, "row")}`;

/** Say what a column holds: "Date", or "Text, from Currencies". */
export const holdsInWords = (column: Column): string =>
  column.refers_to ? `From ${column.refers_to.title}` : describeType(column);

const CHANGES: Record<string, (column: string) => string> = {
  create_table: () => "Created the table",
  change_table: () => "Changed its wording",
  remove_table: () => "Removed the table",
  add_column: (column) => `Added the column ${column}`,
  change_column: (column) => `Changed the column ${column}`,
  remove_column: (column) => `Removed the column ${column}`,
};

/** Say what a run did to a table. */
export function tableRunInWords({ changes, inserted, updated, deleted }: TableRun): string {
  const words = [
    ...changes.map(({ kind, column_title }) => CHANGES[kind]?.(column_title ?? "that was removed")),
    inserted && `+${countOf(inserted, "row")}`,
    updated && `${formatNumber(updated)} updated`,
    deleted && `${formatNumber(deleted)} deleted`,
  ].filter(Boolean);
  return words.join(" · ") || "Nothing new";
}

const SPARK_MONTHS = 36;

/** Ask for the shape of a table: its first figure by month, or null if it has none to show. */
export function sparkQuery({ id, columns }: Table): Query | null {
  const day = columns.find(({ format }) => format === "date" || format === "date-time");
  const figure = columns.find((one) => isFigure(one) && !one.is_key && !one.refers_to);
  if (!day || !figure) return null;
  return {
    table_id: id,
    select: [
      { column_id: day.id, bucket: "month" },
      { column_id: figure.id, agg: "avg" },
    ],
    order_by: [{ position: 0, descending: true }],
    limit: SPARK_MONTHS,
  };
}
