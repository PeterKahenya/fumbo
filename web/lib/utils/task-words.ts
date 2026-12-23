/** Tasks in plain words. */

import type { Settings } from "@/lib/types/settings";
import type { Task, TaskSummary } from "@/lib/types/tasks";
import { formatSpan, formatTime } from "./format";
import { describeCron, listOf, namesOf, nextTime, ordinal } from "./schedule";
import type { TaskValues } from "./task-values";

const SCHEME_RE = /^https?:\/\//;

const fullDay = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Africa/Nairobi",
  weekday: "long",
  day: "numeric",
  month: "long",
});

const withoutScheme = (url: string) => url.replace(SCHEME_RE, "").replace(/\/$/, "");

/** Name what a task reads, as briefly as it stays clear. */
export function sourceName(task: TaskSummary): string {
  if (task.source_url) return withoutScheme(task.source_url);
  return task.watch_pattern ?? task.upload?.name ?? task.source_path ?? "";
}

/** Say when a task runs. */
export function triggerWords(task: Pick<Task, "trigger" | "cron">): string {
  if (task.trigger === "file_arrival") return "When a file arrives";
  return task.cron ? describeCron(task.cron) : "Once";
}

function whenWords(values: TaskValues): string {
  if (values.trigger === "file_arrival") return "Each time a matching file arrives";
  if (values.trigger === "one_off") return "Right after you create it";
  if (values.keptCron) return "On its own schedule";
  const { repeat, days, dayOfMonth, time } = values;
  if (repeat === "monthly") return `On the ${ordinal(dayOfMonth)} of every month at ${time}`;
  if (repeat === "daily" || days.length === 7) return `Every day at ${time}`;
  return days.length ? `Every ${listOf(namesOf(days))} at ${time}` : "At the times you choose";
}

function whatWords(values: TaskValues): string {
  if (values.source === "web_page") {
    return values.url.trim() ? withoutScheme(values.url.trim()) : "the page you choose";
  }
  if (values.source === "file") {
    return values.upload?.name ?? values.keptFile ?? "the file you choose";
  }
  return values.pattern.trim()
    ? `each new file matching ${values.pattern.trim()}`
    : "each new file that matches";
}

function startWords(values: TaskValues, now: Date): string {
  if (values.trigger === "file_arrival") {
    return "Nothing runs until a file arrives. Files already in the folder are left alone.";
  }
  if (values.trigger === "one_off") return "Runs once. You can run it again from the task's page.";
  const next = values.keptCron ? null : nextTime(values, now);
  if (!next) return "It keeps the schedule it has.";
  // Some browsers put a comma after the weekday.
  const day = fullDay.format(next).replace(",", "");
  return `First run: ${day}, ${formatTime(next)} Nairobi time.`;
}

/**
 * Say what a task will do, while it's being filled in.
 *
 * @returns The task as one sentence, and what people should know about it besides.
 */
export function describeTask(
  values: TaskValues,
  settings: Settings,
  now: Date,
): { lead: string; notes: string[] } {
  const wait = formatSpan(settings.approval_timeout_minutes * 60);
  return {
    lead: `${whenWords(values)}, Fumbo will read ${whatWords(values)} and store what it finds in tables, creating or adjusting them as needed.`,
    notes: [
      `New tables, changed or removed columns, and edits to stored figures wait for an admin, up to ${wait}.`,
      settings.new_table_visibility === "all"
        ? "Explorers see the tables it creates straight away."
        : "Tables it creates stay hidden from explorers until access is granted.",
      startWords(values, now),
    ],
  };
}
