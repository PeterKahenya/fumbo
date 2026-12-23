import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { changesInWords, runTitle, tookSeconds, triggerInWords } from "@/lib/utils/run-words";
import { makeListedRun, makeRun, theRun } from "../../fixtures";

beforeEach(() => {
  vi.useFakeTimers({ now: new Date("2026-12-18T12:31:00Z") });
});
afterEach(() => vi.useRealTimers());

const none = { inserted: 0, updated: 0, deleted: 0, already_stored: 0, structure: 0 };

test("a run is named by its task and number", () => {
  expect(runTitle(theRun)).toBe("CBK weekly bulletin #148");
});

test.each([
  [{ inserted: 1200 }, "+1,200 rows"],
  [{ inserted: 71, updated: 4, structure: 1 }, "+71 rows · 4 updated · 1 change to a table"],
  [{ deleted: 1 }, "1 deleted"],
  [{ structure: 2 }, "2 changes to tables"],
  [{ already_stored: 40 }, "Nothing new, 40 already stored"],
  [{}, "Nothing stored"],
])("%o reads %s", (changes, words) => {
  expect(changesInWords({ ...none, ...changes })).toBe(words);
});

test("a run took from its start to its end, or until now", () => {
  expect(tookSeconds(makeListedRun())).toBe(134);
  expect(tookSeconds(makeListedRun({ finished_at: null }))).toBe(60);
  expect(tookSeconds(makeListedRun({ started_at: null, finished_at: null }))).toBeNull();
});

test.each([
  [{ trigger: "recurring" }, "Started by the schedule"],
  [{ trigger: "one_off", triggered_by: "Amina Wanjiru" }, "Started by Amina Wanjiru"],
  [{ trigger: "one_off" }, "Started once"],
  [{ trigger: "file_arrival", trigger_file: "a.csv" }, "Started when a.csv arrived"],
  [
    { trigger: "rerun", triggered_by: "Brian Otieno", rerun_of: { id: theRun.id, number: 3 } },
    "Re-run of #3 by Brian Otieno",
  ],
] as const)("%o is %s", (run, words) => {
  expect(triggerInWords(makeRun(run))).toBe(words);
});
