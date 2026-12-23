import { expect, test } from "vitest";
import { describeTask, sourceName } from "@/lib/utils/task-words";
import type { TaskValues } from "@/lib/utils/task-values";
import { emptyTask } from "@/lib/utils/task-values";
import { makeSettings, makeTask } from "../../fixtures";

const now = new Date("2026-12-23T09:00:00Z");
const describe = (values: Partial<TaskValues>, settings = makeSettings()) =>
  describeTask({ ...emptyTask, ...values }, settings, now);

test("a web page on a schedule", () => {
  const { lead, notes } = describe({
    source: "web_page",
    url: "https://www.centralbank.go.ke/weekly-bulletin",
  });
  expect(lead).toBe(
    "Every Friday at 15:30, Fumbo will read www.centralbank.go.ke/weekly-bulletin and store what it finds in tables, creating or adjusting them as needed.",
  );
  expect(notes.at(-1)).toBe("First run: Friday 25 December, 15:30 Nairobi time.");
});

test("an upload, once", () => {
  const { lead, notes } = describe({
    source: "file",
    trigger: "one_off",
    upload: { id: "x", name: "auctions.xlsx" },
  });
  expect(lead).toMatch(/^Right after you create it, Fumbo will read auctions\.xlsx and store/);
  expect(notes.at(-1)).toBe("Runs once. You can run it again from the task's page.");
});

test("files that arrive", () => {
  const { lead, notes } = describe({
    source: "watched",
    trigger: "file_arrival",
    pattern: "nse/daily_*.csv",
  });
  expect(lead).toMatch(
    /^Each time a matching file arrives, Fumbo will read each new file matching nse\/daily_\*\.csv/,
  );
  expect(notes.at(-1)).toBe(
    "Nothing runs until a file arrives. Files already in the folder are left alone.",
  );
});

test("the settings say how long changes wait and who sees new tables", () => {
  expect(describe({}).notes).toEqual(
    expect.arrayContaining([
      "New tables, changed or removed columns, and edits to stored figures wait for an admin, up to 1 hour.",
      "Tables it creates stay hidden from explorers until access is granted.",
    ]),
  );
  const open = makeSettings({ new_table_visibility: "all", approval_timeout_minutes: 240 });
  expect(describe({}, open).notes).toEqual(
    expect.arrayContaining([
      expect.stringContaining("up to 4 hours."),
      "Explorers see the tables it creates straight away.",
    ]),
  );
});

test("before anything is filled in, it still reads as a sentence", () => {
  expect(describe({ days: [] }).lead).toMatch(
    /^At the times you choose, Fumbo will read the page you choose and store/,
  );
});

test("a source is named without what everyone knows", () => {
  expect(sourceName(makeTask())).toBe("www.centralbank.go.ke/weekly-bulletin");
  expect(
    sourceName(makeTask({ source: "watched", source_url: null, watch_pattern: "knbs/*.pdf" })),
  ).toBe("knbs/*.pdf");
  expect(
    sourceName(
      makeTask({ source: "file", source_url: null, upload: { id: makeTask().id, name: "a.csv" } }),
    ),
  ).toBe("a.csv");
  expect(sourceName(makeTask({ source: "file", source_url: null, source_path: "in/b.csv" }))).toBe(
    "in/b.csv",
  );
});
