import { expect, test } from "vitest";
import { describeCron, fromCron, nextTime, toCron, type Schedule } from "@/lib/utils/schedule";

const at = (extra: Partial<Schedule>): Schedule => ({
  repeat: "weekly",
  time: "15:30",
  days: [5],
  dayOfMonth: 1,
  ...extra,
});

test.each<[string, Schedule]>([
  ["30 15 * * 5", at({})],
  ["0 6 * * *", at({ repeat: "daily", time: "06:00" })],
  ["30 15 * * 1,3,5", at({ days: [5, 1, 3] })],
  ["0 6 1 * *", at({ repeat: "monthly", time: "06:00" })],
])("a schedule is written %s and read back", (cron, schedule) => {
  expect(toCron(schedule)).toBe(cron);
  expect(toCron(fromCron(cron)!)).toBe(cron);
});

test("Sunday can be written either way", () => {
  expect(fromCron("0 6 * * 7")?.days).toEqual([0]);
});

test.each(["*/5 * * * *", "0 6 1 1 *", "0 6 1 * 1", "0 6 * * MON", "nonsense", "99 99 * * *"])(
  "a schedule the form can't show isn't guessed at: %s",
  (cron) => expect(fromCron(cron)).toBeNull(),
);

test.each([
  ["30 15 * * 5", "Fridays at 15:30"],
  ["30 15 * * 1,3,5", "Mondays, Wednesdays and Fridays at 15:30"],
  ["0 6 * * *", "Every day at 06:00"],
  ["0 6 * * 0,1,2,3,4,5,6", "Every day at 06:00"],
  ["0 6 1 * *", "Monthly on the 1st at 06:00"],
  ["0 9 22 * *", "Monthly on the 22nd at 09:00"],
  ["0 9 13 * *", "Monthly on the 13th at 09:00"],
  ["*/5 * * * *", "On its own schedule"],
])("%s reads %s", (cron, words) => {
  expect(describeCron(cron)).toBe(words);
});

test.each<[string, Partial<Schedule>, string, string]>([
  ["later this week", {}, "2026-12-23T09:00:00Z", "2026-12-25T12:30:00.000Z"],
  ["later today", {}, "2026-12-25T09:00:00Z", "2026-12-25T12:30:00.000Z"],
  ["next week", {}, "2026-12-25T13:00:00Z", "2027-01-01T12:30:00.000Z"],
  ["tomorrow", { repeat: "daily" }, "2026-12-25T13:00:00Z", "2026-12-26T12:30:00.000Z"],
  [
    "in a month that has the day",
    { repeat: "monthly", dayOfMonth: 31 },
    "2027-02-02T09:00:00Z",
    "2027-03-31T12:30:00.000Z",
  ],
])("the next time is %s", (_, schedule, now, expected) => {
  expect(nextTime(at(schedule), new Date(now))?.toISOString()).toBe(expected);
});

test("without a day there is no next time", () => {
  expect(nextTime(at({ days: [] }), new Date())).toBeNull();
});
