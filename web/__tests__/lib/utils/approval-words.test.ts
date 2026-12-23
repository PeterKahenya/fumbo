import { expect, test } from "vitest";
import {
  approvalTitle,
  consequences,
  kindLabel,
  operationTitle,
  OUTCOME_NAMES,
} from "@/lib/utils/approval-words";
import { makeChange, makeOperation } from "../../fixtures";

test.each([
  [
    { kind: "create_table", table_title: "Foreign exchange reserves" },
    "Create a table: Foreign exchange reserves",
    "New table",
  ],
  [{ kind: "remove_table", table_title: "Old rates" }, "Remove a table: Old rates", "Remove data"],
  [
    { kind: "change_column", column_title: "Amount accepted" },
    "Change the Amount accepted column of Exchange rates",
    "Change a column",
  ],
  [
    { kind: "remove_column", table_title: "Domestic debt", column_title: "Notes" },
    "Remove the Notes column from Domestic debt",
    "Remove data",
  ],
  [{ kind: "update_rows", count: 4 }, "Correct 4 rows in Exchange rates", "Revised figures"],
  [
    { kind: "update_rows", count: 1, is_revision: false },
    "Change 1 row in Exchange rates",
    "Change rows",
  ],
  [
    { kind: "delete_rows", table_title: "Fuel pump prices", count: 12 },
    "Delete 12 rows from Fuel pump prices",
    "Remove data",
  ],
] as const)("%o reads %s", (change, title, label) => {
  const made = makeChange(change);
  expect(approvalTitle(made)).toBe(title);
  expect(kindLabel(made)).toBe(label);
});

test("with the preview, a title says more", () => {
  expect(operationTitle(makeOperation())).toBe("Correct 4 rows in Exchange rates for 11 Dec 2026");
  const column = {
    title: "Amount accepted",
    description: "",
    format: null,
    sql_type: null,
    is_key: false,
    is_required: false,
    refers_to: null,
  };
  const change = makeOperation({
    kind: "change_column",
    preview: {
      column_title: "Amount accepted",
      before: { ...column, type: "string" },
      after: { ...column, type: "number" },
    },
  });
  expect(operationTitle(change)).toBe("Store “Amount accepted” as a number");
});

test("what follows from each answer is said for every kind", () => {
  for (const kind of [
    "create_table",
    "remove_table",
    "change_column",
    "remove_column",
    "update_rows",
    "delete_rows",
  ] as const) {
    const { approved, rejected } = consequences(makeOperation({ kind }));
    expect(approved).toMatch(/\.$/);
    expect(rejected).toMatch(/\.$/);
  }
});

test("outcomes use the exact words", () => {
  expect(OUTCOME_NAMES).toEqual({
    proposed: "Waiting for a decision",
    approved: "Approved",
    applied: "Approved",
    failed: "Approved",
    rejected: "Rejected",
    timed_out: "Timed out",
    cancelled: "Cancelled",
  });
});
