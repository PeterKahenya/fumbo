import type { Activity, RecentTable } from "@/lib/types/home";
import { countOf, daysAgo, formatNumber } from "./format";
import { runTitle } from "./run-words";

const LISTED_TABLES = 6; // as many as the service lists on Home
const WEEK_DAYS = 7;

const HAPPENED: Record<Activity["kind"], string> = {
  started: "started",
  waiting: "asked for approval",
  completed: "completed",
  failed: "failed",
  cancelled: "was cancelled",
  rolled_back: "was rolled back",
};

/** Say what happened to a run: "CBK weekly bulletin #148 started". */
export const activityInWords = ({ kind, run }: Pick<Activity, "kind" | "run">): string =>
  `${runTitle(run)} ${HAPPENED[kind]}`;

/** Say what the latest run did to a table's rows. */
export function lastChangeInWords(change: RecentTable["last_change"]): string {
  if (!change) return "—";
  const { inserted, updated, deleted } = change;
  return [
    inserted && `+${countOf(inserted, "row")}`,
    updated && `${formatNumber(updated)} updated`,
    deleted && `${formatNumber(deleted)} deleted`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Say how many of the tables Home lists changed in the last seven days. */
export function updatedThisWeek(tables: readonly RecentTable[], now: Date = new Date()): string {
  const count = tables.filter(
    ({ last_changed_at }) => daysAgo(last_changed_at, now) < WEEK_DAYS,
  ).length;
  if (!count) return "No tables updated this week";
  if (count === LISTED_TABLES) return `${count} or more tables updated this week`;
  return `${countOf(count, "table")} updated this week`;
}
