import { expect, test } from "vitest";
import { emptyTask, problemsOf, toNewTask, toTaskChange, valuesOf } from "@/lib/utils/task-values";
import { makeTask, uuid } from "../../fixtures";

const filled = {
  ...emptyTask,
  name: "CBK weekly bulletin",
  url: "https://www.centralbank.go.ke/weekly-bulletin",
};

test("only what goes with the source and trigger is sent", () => {
  expect(toNewTask({ ...filled, pattern: "left/over.csv" })).toEqual({
    name: "CBK weekly bulletin",
    description: "",
    source: "web_page",
    source_url: "https://www.centralbank.go.ke/weekly-bulletin",
    trigger: "recurring",
    cron: "30 15 * * 5",
    timezone: "Africa/Nairobi",
    special_instructions: "",
  });
});

test("an upload is sent by its ID", () => {
  const values = {
    ...filled,
    source: "file",
    trigger: "one_off",
    upload: { id: uuid(70), name: "a.csv" },
  } as const;
  expect(toNewTask(values)).toMatchObject({
    source: "file",
    trigger: "one_off",
    upload_id: uuid(70),
  });
  expect(toNewTask(values)).not.toHaveProperty("cron");
});

test("a stored task fills the form in", () => {
  expect(valuesOf(makeTask({ cron: "0 6 1 * *" }))).toMatchObject({
    name: "CBK weekly bulletin",
    source: "web_page",
    url: "https://www.centralbank.go.ke/weekly-bulletin",
    trigger: "recurring",
    repeat: "monthly",
    time: "06:00",
    dayOfMonth: 1,
    instructions: "Use the mean rate.",
  });
});

test("a schedule the form can't show is left as it is", () => {
  const task = makeTask({ cron: "*/5 * * * *" });
  const values = valuesOf(task);
  expect(values.keptCron).toBe("*/5 * * * *");
  expect(toTaskChange(values, task)).toMatchObject({ cron: "*/5 * * * *" });
});

test("a task keeps the time zone it was made in", () => {
  const task = makeTask({ timezone: "Europe/London" });
  expect(toTaskChange(valuesOf(task), task)).toMatchObject({ timezone: "Europe/London" });
});

test("a file that isn't replaced isn't sent again", () => {
  const task = makeTask({
    source: "file",
    source_url: null,
    source_path: "in/b.csv",
    trigger: "one_off",
    cron: null,
  });
  const change = toTaskChange(valuesOf(task), task);
  expect(change).not.toHaveProperty("upload_id");
  expect(problemsOf(valuesOf(task))).toEqual({});
});

test("what's missing is said field by field", () => {
  expect(problemsOf({ ...emptyTask, days: [] })).toEqual({
    name: "Give the task a name.",
    source_url: "Give the page's web address.",
    cron: "Choose at least one day.",
  });
  expect(problemsOf({ ...filled, source: "watched", trigger: "file_arrival" })).toEqual({
    watch_pattern: "Say which files this task handles.",
  });
  expect(problemsOf({ ...filled, source: "file" })).toEqual({ upload_id: "Choose a file." });
});
