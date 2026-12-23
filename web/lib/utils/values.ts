/** Stored values as people read them. */

import { formatDate, formatDateTime, formatNumber, formatTime } from "./format";

/** What a column holds, as far as writing its values goes. */
export type ValueType = {
  /** One of JSON's kinds of value: string, number, integer, boolean, object or array. */
  type: string;
  format: string | null;
  /** How many decimals its numbers have; null if it varies. */
  decimals: number | null;
};

const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;
const MOMENT_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/;
const NUMBER_RE = /^-?\d+(\.\d+)?$/;
const SCALE_RE = /^(?:NUMERIC|DECIMAL)\(\d+, ?(\d+)\)$/i;
const NOTHING = "—";

/** Return how many decimals a column's numbers have, from how they're stored. */
export function decimalsOf(storedAs: string | null): number | null {
  const scale = SCALE_RE.exec(storedAs ?? "")?.[1];
  return scale === undefined ? null : Number(scale);
}

const isNumeric = (of: ValueType) => of.type === "number" || of.type === "integer";

/** Whether a column's values go right, in figures. */
export const isFigure = isNumeric;

/** Round an average and the like, whose digits have no end. Exact numbers come as text. */
function rounded(value: number): number {
  const wholeDigits = Math.max(0, Math.floor(Math.log10(Math.abs(value) || 1)) + 1);
  return Number(value.toPrecision(Math.min(21, wholeDigits + 4)));
}

/** Write a stored value. Without the column, only what can't be mistaken is dressed up. */
export function formatValue(value: unknown, of?: ValueType): string {
  if (value === null || value === undefined || value === "") return NOTHING;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) return value.map((item) => formatValue(item)).join(", ");
  if (typeof value === "object") {
    return Object.entries(value)
      .map(([name, item]) => `${name}: ${formatValue(item)}`)
      .join(", ");
  }
  if (typeof value === "number" || (of && isNumeric(of) && NUMBER_RE.test(String(value)))) {
    const decimals = of?.decimals ?? undefined;
    const isWorkedOut = typeof value === "number" && decimals === undefined;
    return formatNumber(isWorkedOut ? rounded(value) : (value as number | string), decimals);
  }
  const text = String(value);
  if (DAY_RE.test(text) && of?.format !== "date-time") return formatDate(text);
  if (MOMENT_RE.test(text) && of?.format !== "date") return formatDateTime(text);
  return of?.format === "time" ? text.slice(0, 5) : text;
}

/** Write a stored moment to the minute, for provenance. */
export const formatStamp = (moment: string): string =>
  `${formatDate(moment)} ${formatTime(moment)} EAT`;

/** Write how much a number changed, with its sign, or return null when it isn't a number. */
export function formatDifference(before: unknown, after: unknown): string | null {
  const [from, to] = [before, after].map(String) as [string, string];
  if (!NUMBER_RE.test(from) || !NUMBER_RE.test(to)) return null;
  const decimals = Math.max(...[from, to].map((number) => number.split(".")[1]?.length ?? 0));
  const difference = Number(to) - Number(from);
  const words = formatNumber(difference, decimals);
  return difference > 0 ? `+${words}` : words;
}

/** Say what a column holds: "Number, 4 decimals". */
export function describeType(of: ValueType): string {
  if (of.format === "date") return "Date";
  if (of.format === "date-time") return "Date and time";
  if (of.format === "time") return "Time of day";
  if (of.type === "integer") return "Whole number";
  if (of.type === "boolean") return "Yes or no";
  if (of.type === "string") return "Text";
  if (of.type !== "number") return "Several values";
  if (of.decimals === null) return "Number";
  return `Number, ${of.decimals} ${of.decimals === 1 ? "decimal" : "decimals"}`;
}
