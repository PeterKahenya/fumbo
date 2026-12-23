/** Schedules as people choose them, and the cron lines they are stored as. */

export const REPEATS = ["daily", "weekly", "monthly"] as const;
export const WEEKDAYS = [
  "Sunday",
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
] as const;

export type Schedule = {
  repeat: (typeof REPEATS)[number];
  /** The time of day, as "15:30". */
  time: string;
  /** For a weekly schedule: 0 is Sunday. */
  days: readonly number[];
  /** For a monthly schedule. */
  dayOfMonth: number;
};

const CRON_RE = /^(\d{1,2}) (\d{1,2}) (\*|\d{1,2}) \* (\*|\d(?:,\d)*)$/;
const NAIROBI_OFFSET_MS = 3 * 3_600_000; // East Africa Time has no summer time
const DAY_MS = 86_400_000;
const LONGEST_WAIT_DAYS = 62; // the 31st comes again within two months

const pad = (value: string | number) => String(value).padStart(2, "0");
const inOrder = (days: readonly number[]) => [...days].sort((a, b) => a - b);

/** Write a schedule as a cron line. */
export function toCron({ repeat, time, days, dayOfMonth }: Schedule): string {
  const [hour, minute] = time.split(":").map(Number);
  const day = repeat === "monthly" ? dayOfMonth : "*";
  const weekdays = repeat === "weekly" ? inOrder(days).join(",") : "*";
  return `${minute} ${hour} ${day} * ${weekdays}`;
}

/** Read a cron line back, or return null when it says something people can't choose here. */
export function fromCron(cron: string): Schedule | null {
  const [, minute, hour, day, weekdays] = CRON_RE.exec(cron.trim()) ?? [];
  if (!minute || !hour || !day || !weekdays) return null;
  if (day !== "*" && weekdays !== "*") return null;
  if (Number(minute) > 59 || Number(hour) > 23) return null;
  if (day !== "*" && (Number(day) < 1 || Number(day) > 31)) return null;
  const chosen = weekdays === "*" ? [] : weekdays.split(",").map(Number);
  if (chosen.some((weekday) => weekday > 7)) return null;
  return {
    repeat: weekdays !== "*" ? "weekly" : day !== "*" ? "monthly" : "daily",
    time: `${pad(hour)}:${pad(minute)}`,
    days: inOrder([...new Set(chosen.map((weekday) => weekday % 7))]), // 7 is Sunday too
    dayOfMonth: day === "*" ? 1 : Number(day),
  };
}

/** Join words as a list: "Mondays, Wednesdays and Fridays". */
export function listOf(words: readonly string[]): string {
  return words.length < 2
    ? (words[0] ?? "")
    : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;
}

/** Write a day of the month: "1st", "22nd", "13th". */
export function ordinal(day: number): string {
  const isTeen = day % 100 >= 11 && day % 100 <= 13;
  const ending = isTeen ? "th" : ({ 1: "st", 2: "nd", 3: "rd" }[day % 10] ?? "th");
  return `${day}${ending}`;
}

/** Return a week's days in the order people read them, from Monday. */
export function namesOf(days: readonly number[]): string[] {
  return [...days].sort((a, b) => ((a + 6) % 7) - ((b + 6) % 7)).map((day) => WEEKDAYS[day]!);
}

/** Say when a stored schedule runs. */
export function describeCron(cron: string): string {
  const schedule = fromCron(cron);
  if (!schedule) return "On its own schedule";
  const { repeat, time, days, dayOfMonth } = schedule;
  if (repeat === "monthly") return `Monthly on the ${ordinal(dayOfMonth)} at ${time}`;
  if (repeat === "daily" || days.length === 7) return `Every day at ${time}`;
  return `${listOf(namesOf(days).map((day) => `${day}s`))} at ${time}`;
}

/** Return the first time after `now` that a schedule comes round, in East Africa Time. */
export function nextTime(schedule: Schedule, now: Date): Date | null {
  const [hour = 0, minute = 0] = schedule.time.split(":").map(Number);
  const today = new Date(now.getTime() + NAIROBI_OFFSET_MS); // its UTC fields read as Nairobi's
  today.setUTCHours(hour, minute, 0, 0);
  for (let wait = 0; wait <= LONGEST_WAIT_DAYS; wait++) {
    const local = new Date(today.getTime() + wait * DAY_MS);
    const comesRound =
      schedule.repeat === "daily" ||
      (schedule.repeat === "weekly" && schedule.days.includes(local.getUTCDay())) ||
      (schedule.repeat === "monthly" && schedule.dayOfMonth === local.getUTCDate());
    const moment = new Date(local.getTime() - NAIROBI_OFFSET_MS);
    if (comesRound && moment > now) return moment;
  }
  return null;
}
