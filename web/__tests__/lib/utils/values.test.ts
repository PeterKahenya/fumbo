import { expect, test } from "vitest";
import { describeType, formatDifference, formatValue } from "@/lib/utils/values";

const column = (type: string, format: string | null = null, decimals: number | null = null) => ({
  type,
  format,
  decimals,
});

test.each([
  [null, column("string"), "—"],
  ["129.31", column("number", null, 4), "129.3100"],
  [-5, column("integer"), "−5"],
  ["2026-12-11", column("string", "date"), "11 Dec 2026"],
  ["2026-12-11T12:30:00Z", column("string", "date-time"), "Fri 11 Dec 2026, 15:30 EAT"],
  [true, column("boolean"), "Yes"],
  [false, column("boolean"), "No"],
  ["US dollar", column("string"), "US dollar"],
  ["15:30:00", column("string", "time"), "15:30"],
])("%s is written %s", (value, of, words) => {
  expect(formatValue(value, of)).toBe(words);
});

test("without knowing the column, a value is still readable", () => {
  expect(formatValue("2026-12-11")).toBe("11 Dec 2026");
  expect(formatValue("129.3100")).toBe("129.3100");
  expect(formatValue(1234.5)).toBe("1,234.5");
  expect(formatValue("0712345678")).toBe("0712345678");
  expect(formatValue({ a: 1 })).toBe("a: 1");
  expect(formatValue(["x", "y"])).toBe("x, y");
});

test.each([
  ["129.3100", "129.2875", "−0.0225"],
  ["83.0911", "83.1145", "+0.0234"],
  [10, 12, "+2"],
  ["5", "5", "0"],
])("from %s to %s is %s", (before, after, words) => {
  expect(formatDifference(before, after)).toBe(words);
});

test("words have no difference", () => {
  expect(formatDifference("a", "b")).toBeNull();
  expect(formatDifference(null, "5")).toBeNull();
  expect(formatDifference("2026-12-11", "2026-12-12")).toBeNull();
});

test.each([
  [column("number", null, 4), "Number, 4 decimals"],
  [column("number", null, 1), "Number, 1 decimal"],
  [column("number"), "Number"],
  [column("integer"), "Whole number"],
  [column("string", "date"), "Date"],
  [column("string", "date-time"), "Date and time"],
  [column("string", "time"), "Time of day"],
  [column("boolean"), "Yes or no"],
  [column("string"), "Text"],
  [column("object"), "Several values"],
])("a column is described by what it holds", (of, words) => {
  expect(describeType(of)).toBe(words);
});

test("a figure that was worked out isn't written to its last digit", () => {
  expect(formatValue(91.66125538461539)).toBe("91.6613");
  expect(formatValue("91.66125538461539")).toBe("91.66125538461539");
});
