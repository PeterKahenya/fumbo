/** What a rollback undoes, in plain words. */

import type { PlannedChange } from "@/lib/types/rollbacks";
import { countOf } from "./format";

/** Say what rolling back does about one kind of change. */
export function revertWords({ change, table, column, count }: PlannedChange): string {
  const rows = countOf(count, "row");
  switch (change) {
    case "insert_row":
    case "insert_rows":
      return `Remove the ${rows} it added to ${table}`;
    case "update_rows":
      return `Put back the ${rows} it changed in ${table}`;
    case "delete_rows":
      return `Bring back the ${rows} it deleted from ${table}`;
    case "create_table":
      return `Remove the table it created: ${table}`;
    case "remove_table":
      return `Bring back the table it removed: ${table}`;
    case "change_table":
      return `Put back the wording of ${table}`;
    case "add_column":
      return `Remove the ${column ?? "new"} column it added to ${table}`;
    case "change_column":
      return `Put back the ${column ?? "changed"} column of ${table} as it was`;
    case "remove_column":
      return `Bring back the ${column ?? "removed"} column of ${table}`;
  }
}

/** Name what a rollback leaves as it is. */
export function keptWords({ change, table, column, count }: PlannedChange): string {
  const rows = countOf(count, "row");
  switch (change) {
    case "insert_row":
    case "insert_rows":
      return `${rows} it added to ${table}`;
    case "update_rows":
      return `${rows} it changed in ${table}`;
    case "delete_rows":
      return `${rows} it deleted from ${table}`;
    case "create_table":
    case "remove_table":
    case "change_table":
      return `The table ${table}`;
    default:
      return `The ${column ?? "changed"} column of ${table}`;
  }
}
