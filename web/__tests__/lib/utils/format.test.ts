import { afterEach, beforeEach, expect, test, vi } from "vitest";
import {
  daysAgo,
  formatCountdown,
  formatLongDate,
  greeting,
  formatTimeOfDay,
  countOf,
  formatBytes,
  formatDate,
  formatDateTime,
  formatElapsed,
  formatNumber,
  formatSpan,
  formatTimeLeft,
  formatWhen,
  initials,
} from "@/lib/utils/format";

beforeEach(() => {
  vi.useFakeTimers({ now: new Date("2026-12-18T12:00:00Z") });
});
afterEach(() => vi.useRealTimers());

test("dates are written day, month, year, in East Africa Time", () => {
  expect(formatDate("2026-12-18T22:30:00Z")).toBe("19 Dec 2026");
  expect(formatDate("2026-12-18")).toBe("18 Dec 2026");
  expect(formatDate("2026-09-01")).toBe("1 Sep 2026");
});

test("where timing matters, the weekday and time are added", () => {
  expect(formatDateTime("2026-12-18T12:30:00Z")).toBe("Fri 18 Dec 2026, 15:30 EAT");
});

test.each([
  ["2026-12-18T07:42:00Z", "10:42"],
  ["2026-12-17T07:42:00Z", "Yesterday"],
  ["2026-12-12T07:42:00Z", "12 Dec"],
  ["2025-12-12T07:42:00Z", "12 Dec 2025"],
])("a recent moment is short: %s is %s", (moment, words) => {
  expect(formatWhen(moment)).toBe(words);
});

test.each([
  [14, "14s"],
  [134, "2m 14s"],
  [3_600 + 5 * 60, "1h 5m"],
])("%i seconds took %s", (seconds, words) => {
  expect(formatElapsed(seconds)).toBe(words);
});

test.each([
  [42 * 60 + 10, "42 min left"],
  [30, "less than a minute left"],
  [3 * 3_600 + 60, "3 h left"],
  [50 * 3_600, "2 days left"],
])("%i seconds is %s", (seconds, words) => {
  expect(formatTimeLeft(seconds)).toBe(words);
});

test.each([
  [15, "15 seconds"],
  [60, "1 minute"],
  [900, "15 minutes"],
  [3_600, "1 hour"],
  [86_400, "24 hours"],
  [5_400, "90 minutes"],
])("a setting of %i seconds reads %s", (seconds, words) => {
  expect(formatSpan(seconds)).toBe(words);
});

test("numbers have commas and a real minus sign", () => {
  expect(formatNumber(1234567)).toBe("1,234,567");
  expect(formatNumber("-1234.5", 2)).toBe("−1,234.50");
  expect(formatNumber("12345678901234567890.1234", 4)).toBe("12,345,678,901,234,567,890.1234");
});

test("counts agree with their noun", () => {
  expect(countOf(1, "row")).toBe("1 row");
  expect(countOf(1200, "row")).toBe("1,200 rows");
  expect(countOf(2, "summary", "summaries")).toBe("2 summaries");
});

test("sizes are short", () => {
  expect(formatBytes(900)).toBe("900 bytes");
  expect(formatBytes(2_400_000)).toBe("2.3 MB");
  expect(formatBytes(12_000)).toBe("12 KB");
});

test("initials come from a name, or from an email until there is one", () => {
  expect(initials("Amina Wanjiru")).toBe("AW");
  expect(initials("Amina Njeri Wanjiru")).toBe("AW");
  expect(initials("brian.otieno@example.com")).toBe("B");
});

test.each([
  [2_832, "47:12"],
  [59, "0:59"],
  [7_265, "2:01:05"],
  [-4, "0:00"],
])("%s seconds are counted down as %s", (seconds, words) => {
  expect(formatCountdown(seconds)).toBe(words);
});

test("a log's times go to the second", () => {
  expect(formatTimeOfDay("2026-12-18T12:30:41.5Z")).toBe("15:30:41");
});

test.each([
  ["2026-12-18T02:00:00Z", "Good morning"],
  ["2026-12-18T08:59:00Z", "Good morning"],
  ["2026-12-18T09:00:00Z", "Good afternoon"],
  ["2026-12-18T14:59:00Z", "Good afternoon"],
  ["2026-12-18T15:00:00Z", "Good evening"],
  ["2026-12-17T21:00:00Z", "Good morning"], // midnight in Nairobi
])("at %s people are greeted with %s", (now, words) => {
  expect(greeting(new Date(now))).toBe(words);
});

test("a day can be written out in full", () => {
  expect(formatLongDate("2026-12-17T21:30:00Z")).toBe("Friday 18 December 2026");
});

test("days ago are counted by the calendar in East Africa", () => {
  const now = new Date("2026-12-18T05:00:00Z");
  expect(daysAgo("2026-12-17T21:00:00Z", now)).toBe(0);
  expect(daysAgo("2026-12-17T20:59:00Z", now)).toBe(1);
  expect(daysAgo("2026-12-11T12:00:00Z", now)).toBe(7);
});
