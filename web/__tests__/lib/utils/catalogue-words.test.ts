import { expect, test } from "vitest";
import {
  holdsInWords,
  rowsInWords,
  sparkQuery,
  tableRunInWords,
} from "@/lib/utils/catalogue-words";
import { makeColumn, makeTable, makeTableHistory, uuid } from "../../fixtures";

test("an estimated number of rows says so", () => {
  expect(rowsInWords(makeTable())).toBe("18,204 rows");
  expect(rowsInWords(makeTable({ row_count_is_estimate: true }))).toBe("about 18,204 rows");
});

test("a column that refers to another table names it", () => {
  const refers_to = { id: uuid(210), title: "Currencies" };
  expect(holdsInWords(makeColumn({ refers_to }))).toBe("From Currencies");
  expect(holdsInWords(makeColumn())).toBe("Number, 4 decimals");
});

test("a run's work is put in words, newest kinds of change included", () => {
  const [run] = makeTableHistory().runs;
  const change = (kind: string) => ({ kind, column_title: null });
  expect(tableRunInWords({ ...run!, changes: [change("create_table")] })).toBe(
    "Created the table · +62 rows · 4 updated",
  );
  expect(
    tableRunInWords({ ...run!, changes: [change("something_new")], inserted: 0, updated: 0 }),
  ).toBe("Nothing new");
});

test("the shape of a table is its first figure by month, if it has one", () => {
  expect(sparkQuery(makeTable())?.select).toEqual([
    { column_id: uuid(201), bucket: "month" },
    { column_id: uuid(203), agg: "avg" },
  ]);
  expect(sparkQuery(makeTable({ columns: [makeColumn()] }))).toBeNull();
});
