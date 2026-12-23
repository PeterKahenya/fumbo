/** What a chart draws, worked out from its spec and the answer to its query. */

import { scaleLinear } from "d3";
import {
  MAX_LINES,
  type ChartSpec,
  type QueryResult,
  type ResultColumn,
  type StatSpec,
} from "@/lib/types/widgets";
import { formatDate, formatNumber } from "./format";
import { formatDifference, formatValue, isFigure } from "./values";

// --- Colours -------------------------------------------------------------------------------

/** Kept for "Other", which stands for no series of its own. */
const OTHER = "Other";
const OTHER_COLOUR = "var(--color-on-surface-subtle)";
const RAMP_STEPS = 5;
const TENOR_RE = /^\d+[ -](?:day|week|month|year)s?$/i;

const inNameOrder = (names: Iterable<string>): string[] =>
  [...new Set(names)].sort((a, b) => a.localeCompare(b, "en", { numeric: true }));

/**
 * Give each series its colour, by its name, so that the same one keeps it.
 *
 * Names with an order of their own, such as tenors, take the steps of the blue ramp.
 */
export function seriesColours(names: Iterable<string>): Map<string, string> {
  const inOrder = inNameOrder(names);
  const isOrdered =
    inOrder.length > 1 && inOrder.length <= RAMP_STEPS && inOrder.every((n) => TENOR_RE.test(n));
  return new Map(
    inOrder.map((name, index) => {
      if (!isOrdered) return [name, `var(--color-series-${(index % MAX_LINES) + 1})`];
      const step = Math.round((index / (inOrder.length - 1)) * (RAMP_STEPS - 1)) + 1;
      return [name, `var(--color-ramp-${step})`];
    }),
  );
}

// --- Axes ----------------------------------------------------------------------------------

const GRID_LINES = 4;
const MAX_WIDE_BARS = 14;
const WIDE_BAR_SHARE = 0.56;
const BAR_GAP = 2;

export type Grid = { min: number; max: number; ticks: number[] };

/** Choose about four round grid lines that hold every value. */
export function gridOf(values: readonly number[], { fromZero = false } = {}): Grid {
  const all = fromZero ? [...values, 0] : values;
  let [low, high] = all.length ? [Math.min(...all), Math.max(...all)] : [0, 1];
  if (low === high) {
    const room = Math.abs(low) * 0.01 || 1;
    [low, high] = [low - room, high + room];
  }
  const scale = scaleLinear([low, high], [0, 1]).nice(GRID_LINES);
  const [min, max] = scale.domain() as [number, number];
  return { min, max, ticks: scale.ticks(GRID_LINES) };
}

const COMPACT_FROM = 1_000_000;
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });

/** Write the figures beside the grid lines, all with the same number of decimals. */
export function writeTicks(ticks: readonly number[]): string[] {
  if (Math.max(...ticks.map(Math.abs)) >= COMPACT_FROM) {
    return ticks.map((tick) => compact.format(tick).replace("-", "−"));
  }
  const decimals = ticks.map((tick) => String(+tick.toPrecision(12)).split(".")[1]?.length ?? 0);
  return ticks.map((tick) => formatNumber(tick, Math.max(...decimals)));
}

/** Move labels on a line apart so that none covers another, keeping them above `end`. */
export function spread(places: readonly number[], gap: number, end: number): number[] {
  const inOrder = places.map((_, index) => index).sort((a, b) => places[a]! - places[b]!);
  const moved = [...places];
  inOrder.forEach((index, n) => {
    if (n) moved[index] = Math.max(moved[index]!, moved[inOrder[n - 1]!]! + gap);
  });
  inOrder.toReversed().forEach((index, n, all) => {
    moved[index] = Math.min(moved[index]!, n ? moved[all[n - 1]!]! - gap : end);
  });
  return moved;
}

/** Return how wide a bar is in its slot, in pixels. */
export const barWidth = (slot: number, count: number): number =>
  count <= MAX_WIDE_BARS ? slot * WIDE_BAR_SHARE : Math.max(1, slot - BAR_GAP);

/** Choose which of `count` places on an axis get a label: the first, the last, some between. */
export function tickIndexes(count: number, most: number): number[] {
  if (count <= most) return Array.from({ length: count }, (_, index) => index);
  const step = (count - 1) / (most - 1);
  return Array.from({ length: most }, (_, index) => Math.round(index * step));
}

// --- Reading a result ----------------------------------------------------------------------

const DAY_MS = 86_400_000;
const LONG_DAYS = 400; // past a year or so, a day and month don't say which year

const numberOf = (value: unknown): number | null => {
  if (value === null || value === undefined || value === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
};
const isDate = (column: ResultColumn): boolean =>
  column.format === "date" || column.format === "date-time";
const keyOf = (value: unknown): string => String(value ?? "");

/** One place on the horizontal axis. */
export type Mark = { key: string; label: string; short: string; at: number };
export type Axis = "time" | "numbers" | "names";

/** Put what is on an axis in order: dates and numbers by size, names as they came. */
function marksOf(column: ResultColumn, values: readonly unknown[]): { axis: Axis; marks: Mark[] } {
  const distinct = [...new Map(values.map((value) => [keyOf(value), value])).values()];
  const marks = distinct.map((value, index) => {
    const label = formatValue(value, column);
    const at = isDate(column) ? Date.parse(keyOf(value)) : isFigure(column) ? Number(value) : index;
    return { key: keyOf(value), label, short: label, at };
  });
  if (!isDate(column) && !isFigure(column)) return { axis: "names", marks };
  const inOrder = marks.filter(({ at }) => Number.isFinite(at)).sort((a, b) => a.at - b.at);
  if (!isDate(column)) return { axis: "numbers", marks: inOrder };
  return { axis: "time", marks: shortened(inOrder) };
}

/** Write dates as briefly as they stay clear: "11 Dec", "Dec 26" or "2026". */
function shortened(marks: Mark[]): Mark[] {
  const parts = marks.map(({ key }) => formatDate(key).split(" ") as [string, string, string]);
  const span = marks.length ? (marks.at(-1)!.at - marks[0]!.at) / DAY_MS : 0;
  const isMonthly = marks.length > 1 && parts.every(([day]) => day === "1");
  const isYearly = isMonthly && parts.every(([, month]) => month === "Jan");
  return marks.map((mark, index) => {
    const [day, month, year] = parts[index]!;
    if (isYearly) return { ...mark, short: year };
    const isLong = isMonthly || span > LONG_DAYS;
    return { ...mark, short: isLong ? `${month} ${year.slice(2)}` : `${day} ${month}` };
  });
}

export type Series = { name: string; colour: string; values: (number | null)[] };

/** What a line, area or bar chart draws. */
export type Plot = {
  axis: Axis;
  xs: Mark[];
  series: Series[];
  /** How many series there was no room for. */
  leftOut: number;
  /** Write a value as its column is written. */
  write: (value: number | null) => string;
};

/** Work out the lines or bars of a chart. */
export function plotOf(spec: ChartSpec, { columns, rows }: QueryResult): Plot {
  const { axis, marks } = marksOf(
    columns[spec.x]!,
    rows.map((row) => row[spec.x]),
  );
  const places = new Map(marks.map((mark, index) => [mark.key, index]));
  const write = (value: number | null) => formatValue(value, columns[spec.y[0]!]);
  const found = new Map<string, (number | null)[]>();
  const valuesOf = (name: string) => {
    if (!found.has(name))
      found.set(
        name,
        marks.map(() => null),
      );
    return found.get(name)!;
  };
  for (const row of rows) {
    const index = places.get(keyOf(row[spec.x]));
    if (index === undefined) continue;
    for (const y of spec.y) {
      const name =
        typeof spec.series === "number"
          ? formatValue(row[spec.series], columns[spec.series])
          : columns[y]!.title;
      valuesOf(name)[index] = numberOf(row[y]);
    }
  }
  if (typeof spec.series !== "number") {
    const colours = [...found.keys()].map((_, index) => `var(--color-series-${index + 1})`);
    const series = [...found].map(([name, values], n) => ({ name, colour: colours[n]!, values }));
    return { axis, xs: marks, series, leftOut: 0, write };
  }
  return { axis, xs: marks, ...fold(found, isTotal(spec)), write };
}

/** Whether a chart's figures are totals, which can be added to each other. */
function isTotal({ query, y }: ChartSpec): boolean {
  const aggregate = "select" in query ? query.select[y[0]!]?.agg : null;
  return aggregate === "sum" || aggregate === "count";
}

/** Keep as many series as there are colours, the largest ones, and fold the rest if they add up. */
function fold(found: Map<string, (number | null)[]>, canAdd: boolean) {
  const sizeOf = (name: string) =>
    found.get(name)!.reduce<number>((sum, value) => sum + Math.abs(value ?? 0), 0);
  const isTooMany = found.size > MAX_LINES;
  const kept = isTooMany
    ? [...found.keys()]
        .sort((a, b) => sizeOf(b) - sizeOf(a))
        .slice(0, canAdd ? MAX_LINES - 1 : MAX_LINES)
    : [...found.keys()];
  const series: Series[] = [...seriesColours(kept)].map(([name, colour]) => ({
    name,
    colour,
    values: found.get(name)!,
  }));
  if (!isTooMany) return { series, leftOut: 0 };
  const rest = [...found].filter(([name]) => !kept.includes(name)).map(([, values]) => values);
  if (!canAdd) return { series, leftOut: rest.length };
  const values = rest[0]!.map((_, index) => {
    const there = rest.map((one) => one[index]).filter((value) => typeof value === "number");
    return there.length ? there.reduce((sum, value) => sum + value, 0) : null;
  });
  return { series: [...series, { name: OTHER, colour: OTHER_COLOUR, values }], leftOut: 0 };
}

export type Point = { x: number; y: number; series: string };

/** Work out the points of a scatter chart. */
export function pointsOf(spec: ChartSpec, { columns, rows }: QueryResult) {
  const [xColumn, yColumn] = [columns[spec.x]!, columns[spec.y[0]!]!];
  const points = rows.flatMap((row): Point[] => {
    const given = row[spec.x];
    const x = isDate(xColumn) ? numberOf(Date.parse(keyOf(given))) : numberOf(given);
    const y = numberOf(row[spec.y[0]!]);
    if (x === null || y === null) return [];
    const series =
      typeof spec.series === "number"
        ? formatValue(row[spec.series], columns[spec.series])
        : yColumn.title;
    return [{ x, y, series }];
  });
  return {
    points,
    colours: seriesColours(points.map(({ series }) => series)),
    xTitle: xColumn.title,
    yTitle: yColumn.title,
    writeX: (x: number) => (isDate(xColumn) ? formatDate(new Date(x)) : formatValue(x, xColumn)),
    writeY: (y: number) => formatValue(y, yColumn),
  };
}

export type Cell = { x: number; y: number; value: number; shade: number };

/** Work out the cells of a heat map, each with one of five shades. */
export function cellsOf(spec: ChartSpec, { columns, rows }: QueryResult) {
  const [xColumn, yColumn] = [columns[spec.x]!, columns[spec.series!]!];
  const { marks: xs } = marksOf(
    xColumn,
    rows.map((row) => row[spec.x]),
  );
  const ys = inNameOrder(rows.map((row) => formatValue(row[spec.series!], yColumn)));
  const values = rows.map((row) => numberOf(row[spec.y[0]!])).filter((value) => value !== null);
  const [low, high] = [Math.min(...values), Math.max(...values)];
  const cells = rows.flatMap((row): Cell[] => {
    const value = numberOf(row[spec.y[0]!]);
    const x = xs.findIndex(({ key }) => key === keyOf(row[spec.x]));
    if (value === null || x < 0) return [];
    const share = high > low ? (value - low) / (high - low) : 1;
    const shade = Math.min(RAMP_STEPS, Math.floor(share * RAMP_STEPS) + 1);
    return [{ x, y: ys.indexOf(formatValue(row[spec.series!], yColumn)), value, shade }];
  });
  const write = (value: number) => formatValue(value, columns[spec.y[0]!]);
  return { xs, ys, cells, write, title: columns[spec.y[0]!]!.title };
}

/** One figure, with how it got there when it has dates. */
export type Stat = {
  value: string;
  /** How it changed since the one before, with its sign. */
  change: string | null;
  /** The day it's for. */
  at: string | null;
  history: number[];
};

/** Work out what a stat tile shows: the latest figure, or the only one. */
export function statOf(spec: StatSpec, { columns, rows }: QueryResult): Stat {
  const column = columns[spec.value]!;
  const hasTime = typeof spec.time === "number";
  const known = rows.filter((row) => numberOf(row[spec.value]) !== null);
  if (!hasTime) {
    const value = formatValue((known[0] ?? rows[0])?.[spec.value], column);
    return { value, change: null, at: null, history: [] };
  }
  const inOrder = known.toSorted((a, b) => (keyOf(a[spec.time!]) < keyOf(b[spec.time!]) ? -1 : 1));
  const [latest, before] = [inOrder.at(-1), inOrder.at(-2)];
  const { marks } = marksOf(
    columns[spec.time!]!,
    inOrder.map((row) => row[spec.time!]),
  );
  const written = (row: unknown[] | undefined) =>
    column.decimals === null
      ? row?.[spec.value]
      : Number(row?.[spec.value]).toFixed(column.decimals);
  return {
    value: formatValue(latest?.[spec.value], column),
    change: before ? formatDifference(written(before), written(latest)) : null,
    at: marks.at(-1)?.short ?? null,
    history: inOrder.map((row) => Number(row[spec.value])),
  };
}
