import { expect, test } from "vitest";
import { activityInWords, lastChangeInWords, updatedThisWeek } from "@/lib/utils/home-words";
import { makeHome, makeListedRun } from "../../fixtures";

const run = makeListedRun();

test.each([
  ["started", "CBK weekly bulletin #148 started"],
  ["waiting", "CBK weekly bulletin #148 asked for approval"],
  ["completed", "CBK weekly bulletin #148 completed"],
  ["failed", "CBK weekly bulletin #148 failed"],
  ["cancelled", "CBK weekly bulletin #148 was cancelled"],
  ["rolled_back", "CBK weekly bulletin #148 was rolled back"],
] as const)("a run that %s is told in words", (kind, words) => {
  expect(activityInWords({ kind, run })).toBe(words);
});

test("a table's last change counts its rows", () => {
  expect(lastChangeInWords({ inserted: 62, updated: 4, deleted: 0 })).toBe("+62 rows · 4 updated");
  expect(lastChangeInWords({ inserted: 0, updated: 0, deleted: 2 })).toBe("2 deleted");
  expect(lastChangeInWords(null)).toBe("—");
});

test("tables updated this week are counted, as far as is known", () => {
  const now = new Date("2026-12-18T09:00:00Z");
  const table = makeHome().recent_tables[0]!;
  const on = (day: string) => ({ ...table, last_changed_at: `2026-12-${day}T09:00:00Z` });
  expect(updatedThisWeek([on("17"), on("12"), on("11")], now)).toBe("2 tables updated this week");
  expect(updatedThisWeek([on("10")], now)).toBe("No tables updated this week");
  // Home lists six at most, so there may be more.
  expect(updatedThisWeek(Array(6).fill(on("17")), now)).toBe("6 or more tables updated this week");
});
