import { expect, test } from "vitest";
import { operationKind } from "@/lib/types/approvals";
import { keptWords, revertWords } from "@/lib/utils/rollback-words";

const planned = { table: "Exchange rates", column: "Volume", count: 71 };

test.each([
  [
    "insert_rows",
    "Remove the 71 rows it added to Exchange rates",
    "71 rows it added to Exchange rates",
  ],
  [
    "update_rows",
    "Put back the 71 rows it changed in Exchange rates",
    "71 rows it changed in Exchange rates",
  ],
  [
    "add_column",
    "Remove the Volume column it added to Exchange rates",
    "The Volume column of Exchange rates",
  ],
  ["create_table", "Remove the table it created: Exchange rates", "The table Exchange rates"],
] as const)("%s", (change, undone, kept) => {
  expect(revertWords({ ...planned, change })).toBe(undone);
  expect(keptWords({ ...planned, change })).toBe(kept);
});

test("every kind of change has words, with or without a column", () => {
  for (const change of operationKind.options) {
    const words = [revertWords, keptWords].map((say) => say({ ...planned, change, column: null }));
    expect(words.join()).not.toMatch(/null|undefined/);
  }
});
