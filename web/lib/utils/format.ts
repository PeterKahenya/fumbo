/** How dates, spans and numbers are written (DESIGN.md, "Numbers, dates and units"). */

const TIME_ZONE = "Africa/Nairobi"; // everyone reads times in East Africa Time
const DAY_ONLY_RE = /^\d{4}-\d{2}-\d{2}$/;
const DAY_MS = 86_400_000;

const dateParts = new Intl.DateTimeFormat("en-GB", {
  timeZone: TIME_ZONE,
  weekday: "short",
  day: "numeric",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

type Moment = string | Date;

function partsOf(moment: Moment): Record<Intl.DateTimeFormatPartTypes, string> {
  // A day alone is that day everywhere, so it mustn't move with the time zone.
  const date = new Date(
    typeof moment === "string" && DAY_ONLY_RE.test(moment) ? `${moment}T12:00:00Z` : moment,
  );
  const parts = Object.fromEntries(
    dateParts.formatToParts(date).map(({ type, value }) => [type, value]),
  ) as Record<Intl.DateTimeFormatPartTypes, string>;
  return { ...parts, month: parts.month.slice(0, 3) }; // some browsers write "Sept"
}

/** Write a day: "18 Dec 2026". */
export function formatDate(moment: Moment): string {
  const { day, month, year } = partsOf(moment);
  return `${day} ${month} ${year}`;
}

/** Write a time of day: "15:30". */
export function formatTime(moment: Moment): string {
  const { hour, minute } = partsOf(moment);
  return `${hour}:${minute}`;
}

const secondsParts = new Intl.DateTimeFormat("en-GB", {
  timeZone: TIME_ZONE,
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

/** Write a time of day to the second, for a log: "15:30:41". */
export const formatTimeOfDay = (moment: Moment): string => secondsParts.format(new Date(moment));

/** Write a moment whose timing matters: "Fri 18 Dec 2026, 15:30 EAT". */
export function formatDateTime(moment: Moment): string {
  return `${partsOf(moment).weekday} ${formatDate(moment)}, ${formatTime(moment)} EAT`;
}

/** Write a past moment as briefly as it stays clear: "10:42", "Yesterday", "12 Dec". */
export function formatWhen(moment: Moment, now: Date = new Date()): string {
  const day = formatDate(moment);
  if (day === formatDate(now)) return formatTime(moment);
  if (day === formatDate(new Date(now.getTime() - DAY_MS))) return "Yesterday";
  const year = ` ${partsOf(now).year}`;
  return day.endsWith(year) ? day.slice(0, -year.length) : day;
}

const longDate = new Intl.DateTimeFormat("en-GB", {
  timeZone: TIME_ZONE,
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
});

/** Write a day in full: "Friday 18 December 2026". */
export const formatLongDate = (moment: Moment): string =>
  longDate.format(new Date(moment)).replace(",", "");

/** Count the days since a moment by the calendar: 0 for today, 1 for yesterday. */
export function daysAgo(moment: Moment, now: Date = new Date()): number {
  const dayOf = (one: Moment) => Date.parse(`${formatDate(one)} UTC`) / DAY_MS;
  return dayOf(now) - dayOf(moment);
}

/** Greet someone by the time of day. */
export function greeting(now: Date): string {
  const hour = Number(partsOf(now).hour) % 24; // some browsers write midnight as 24
  if (hour < 12) return "Good morning";
  return hour < 18 ? "Good afternoon" : "Good evening";
}

/** Write how long something took: "2m 14s". */
export function formatElapsed(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  const hours = Math.floor(whole / 3_600);
  const minutes = Math.floor((whole % 3_600) / 60);
  if (hours) return `${hours}h ${minutes}m`;
  return minutes ? `${minutes}m ${whole % 60}s` : `${whole}s`;
}

/** Write how long is left before something happens: "42 min left". */
export function formatTimeLeft(seconds: number): string {
  if (seconds < 60) return "less than a minute left";
  if (seconds < 3_600) return `${Math.floor(seconds / 60)} min left`;
  if (seconds < 2 * 86_400) return `${Math.floor(seconds / 3_600)} h left`;
  return `${Math.floor(seconds / 86_400)} days left`;
}

/** Write a countdown: "47:12", or "2:01:05" when there are hours. */
export function formatCountdown(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3_600);
  const parts = [Math.floor((whole % 3_600) / 60), whole % 60];
  const [minutes, rest] = parts.map((part) => String(part).padStart(2, "0"));
  return hours ? `${hours}:${minutes}:${rest}` : `${parts[0]}:${rest}`;
}

/** Write a span that someone set: "15 minutes", "1 hour". */
export function formatSpan(seconds: number): string {
  if (seconds % 3_600 === 0) return countOf(seconds / 3_600, "hour");
  return seconds % 60 === 0 ? countOf(seconds / 60, "minute") : countOf(seconds, "second");
}

/**
 * Write a number with commas and a real minus sign.
 *
 * @param value The number. Exact ones come as text, and keep every digit.
 * @param decimals How many decimals to show; as many as it has if left out.
 */
export function formatNumber(value: number | string, decimals?: number): string {
  const digits =
    decimals === undefined
      ? { maximumFractionDigits: 20 }
      : { minimumFractionDigits: decimals, maximumFractionDigits: decimals };
  // The types don't know yet that numbers written as text are formatted exactly.
  const exact = value as Intl.StringNumericLiteral;
  return new Intl.NumberFormat("en-GB", digits).format(exact).replace("-", "−");
}

/** Write a count with its noun: "1 row", "1,200 rows". */
export function countOf(count: number, noun: string, plural = `${noun}s`): string {
  return `${formatNumber(count)} ${count === 1 ? noun : plural}`;
}

/** Write a file's size: "2.3 MB". */
export function formatBytes(bytes: number): string {
  if (bytes < 1_000) return countOf(bytes, "byte");
  const kilobytes = bytes / 1024;
  if (kilobytes < 1024) return `${formatNumber(Math.round(kilobytes))} KB`;
  return `${formatNumber(kilobytes / 1024, 1)} MB`;
}

/** Return the letters that stand for a person: first and last name, or their email's first. */
export function initials(name: string): string {
  const words = name.includes("@") ? [name] : name.trim().split(/\s+/);
  const ends = words.length > 1 ? [words[0], words.at(-1)] : words;
  return ends.map((word) => word?.[0]?.toUpperCase() ?? "").join("");
}
