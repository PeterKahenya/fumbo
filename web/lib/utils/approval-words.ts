/** Changes that wait for a person, in plain words. */

import type {
  ChangeSummary,
  Operation,
  OperationKind,
  OperationStatus,
  Preview,
  PreviewColumn,
} from "@/lib/types/approvals";
import { countOf } from "./format";
import { decimalsOf, formatValue, type ValueType } from "./values";

/** What became of a change, in exactly these words. */
export const OUTCOME_NAMES: Record<OperationStatus, string> = {
  proposed: "Waiting for a decision",
  approved: "Approved",
  applied: "Approved",
  failed: "Approved", // carrying it out failed; that is told beside it
  rejected: "Rejected",
  timed_out: "Timed out",
  cancelled: "Cancelled",
};

const KIND_LABELS: Record<OperationKind, string> = {
  create_table: "New table",
  change_table: "Change a table",
  remove_table: "Remove data",
  add_column: "New column",
  change_column: "Change a column",
  remove_column: "Remove data",
  insert_row: "New rows",
  insert_rows: "New rows",
  update_rows: "Change rows",
  delete_rows: "Remove data",
};

type Titled = Pick<
  ChangeSummary,
  "kind" | "table_title" | "column_title" | "count" | "is_revision"
>;

export const kindLabel = ({ kind, is_revision }: Pick<Titled, "kind" | "is_revision">): string =>
  kind === "update_rows" && is_revision ? "Revised figures" : KIND_LABELS[kind];

/** Say what a change will do. */
export function approvalTitle(change: Titled): string {
  const { kind, table_title: table, column_title, is_revision } = change;
  const column = column_title ?? "a";
  const rows = countOf(change.count ?? 0, "row");
  const titles: Record<OperationKind, string> = {
    create_table: `Create a table: ${table}`,
    change_table: `Change the wording of ${table}`,
    remove_table: `Remove a table: ${table}`,
    add_column: `Add the ${column} column to ${table}`,
    change_column: `Change the ${column} column of ${table}`,
    remove_column: `Remove the ${column} column from ${table}`,
    insert_row: `Add rows to ${table}`,
    insert_rows: `Add rows to ${table}`,
    update_rows: `${is_revision ? "Correct" : "Change"} ${rows} in ${table}`,
    delete_rows: `Delete ${rows} from ${table}`,
  };
  return titles[kind];
}

const HOLDS: Partial<Record<string, string>> = {
  number: "a number",
  integer: "a whole number",
  string: "text",
  boolean: "yes or no",
  date: "a date",
  "date-time": "a date and time",
  time: "a time of day",
};
const holds = (column: PreviewColumn) => HOLDS[column.format ?? column.type];

/** Return a proposed column's kind of value, for writing its values and describing it. */
export const typeOf = ({ type, format, sql_type }: PreviewColumn): ValueType => ({
  type,
  format,
  decimals: decimalsOf(sql_type),
});

/** Say what a change will do, with what its preview adds. */
export function operationTitle({ kind, preview }: Operation): string {
  const { before, after, filters, column_title } = preview;
  if (kind === "change_column" && before && after && holds(before) !== holds(after)) {
    const now = holds(after);
    if (now) return `Store “${column_title}” as ${now}`;
  }
  const title = approvalTitle({ ...summaryOf(preview), kind });
  const [only, ...more] = filters ?? [];
  if (kind === "update_rows" && only?.op === "=" && !more.length) {
    return `${title} for ${formatValue(only.value)}`;
  }
  return title;
}

const summaryOf = (preview: Preview) => ({
  table_title: preview.table_title,
  column_title: preview.column_title,
  count: preview.count,
  is_revision: preview.is_revision ?? false,
});

/** Say what follows from approving a change, and from rejecting it. */
export function consequences({ kind, preview }: Operation): {
  approved: string;
  rejected: string;
} {
  const stays = "The rest of the run is not affected.";
  const back = "come back if the run is rolled back";
  switch (kind) {
    case "create_table":
      return {
        approved: "The table is created, and the run stores what it finds in it.",
        rejected: `No table is created, and what belongs in it is not stored. ${stays}`,
      };
    case "remove_table":
      return {
        approved: `The table and all its rows are removed. They ${back}.`,
        rejected: `The table stays as it is. ${stays}`,
      };
    case "remove_column":
      return {
        approved: `The column and its values are removed. They ${back}.`,
        rejected: `The column stays as it is. ${stays}`,
      };
    case "change_column": {
      const lost = preview.unconvertible ?? 0;
      return {
        approved: lost
          ? `The column changes. ${countOf(lost, "value")} that can't be converted will be left empty, and ${lost === 1 ? "comes" : "come"} back if the run is rolled back.`
          : `The column changes from now on. The earlier values ${back}.`,
        rejected: `The column stays as it is. ${stays}`,
      };
    }
    case "delete_rows":
      return {
        approved: `The rows are deleted. They ${back}.`,
        rejected: `The rows stay as they are. ${stays}`,
      };
    default:
      return {
        approved: `The stored values are replaced. The earlier values are kept in the run's history and ${back}.`,
        rejected: `The stored values stay as they are, and the new ones are not stored. ${stays}`,
      };
  }
}
