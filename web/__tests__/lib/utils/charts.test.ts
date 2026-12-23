import { describe, expect, test } from "vitest";
import { chartSpec, statSpec, type QueryResult } from "@/lib/types/widgets";
import {
  barWidth,
  cellsOf,
  gridOf,
  plotOf,
  pointsOf,
  seriesColours,
  statOf,
  tickIndexes,
  spread,
  writeTicks,
} from "@/lib/utils/charts";
import { uuid } from "../../fixtures";

const day = { title: "Date", type: "string", format: "date", decimals: null };
const name = { title: "Currency", type: "string", format: null, decimals: null };
const rate = { title: "Mean", type: "number", format: null, decimals: 2 };
const result = (columns: QueryResult["columns"], rows: unknown[][]): QueryResult => ({
  columns,
  rows,
  is_cut_short: false,
});
const asked = (columns: number, aggregate?: string) => ({
  table_id: uuid(1),
  select: Array.from({ length: columns }, (_, n) => ({
    column_id: uuid(10 + n),
    ...(aggregate && n === 1 ? { agg: aggregate } : {}),
  })),
});
const chart = (extra: object, columns = 2, aggregate?: string) =>
  chartSpec.parse({
    kind: "chart",
    chart: "line",
    query: asked(columns, aggregate),
    x: 0,
    y: [1],
    ...extra,
  });

describe("colours", () => {
  test("series take the hues in order, by their names", () => {
    const colours = seriesColours(["US dollar", "Euro", "Yen"]);
    expect(colours.get("Euro")).toBe("var(--color-series-1)");
    expect(colours.get("US dollar")).toBe("var(--color-series-2)");
    expect(colours.get("Yen")).toBe("var(--color-series-3)");
  });

  test("the order rows come in changes no colour", () => {
    expect(seriesColours(["b", "a"])).toEqual(seriesColours(["a", "b"]));
  });

  test("tenors take the blue ramp, from the shortest", () => {
    const colours = seriesColours(["364-day", "91-day", "182-day"]);
    expect([...colours]).toEqual([
      ["91-day", "var(--color-ramp-1)"],
      ["182-day", "var(--color-ramp-3)"],
      ["364-day", "var(--color-ramp-5)"],
    ]);
  });

  test("a colour for what is good or wrong is never one of a series", () => {
    const colours = [...seriesColours("abcdefgh".split("")).values()];
    expect(new Set(colours).size).toBe(8);
    expect(colours.join()).not.toMatch(/warning|critical|serious/);
  });
});

describe("the grid", () => {
  test("has about four lines at round values", () => {
    expect(gridOf([129.21, 129.58]).ticks).toEqual([129.2, 129.3, 129.4, 129.5, 129.6]);
  });

  test("starts at zero for bars, on either side", () => {
    expect(gridOf([430, 498], { fromZero: true }).ticks[0]).toBe(0);
    expect(gridOf([-3, -8], { fromZero: true }).ticks.at(-1)).toBeCloseTo(0);
  });

  test("still has room when every value is the same", () => {
    const { min, max } = gridOf([5, 5]);
    expect(min).toBeLessThan(5);
    expect(max).toBeGreaterThan(5);
  });

  test("bars take 56% of their slot up to 14 of them, and all but a gap after that", () => {
    expect(barWidth(100, 14)).toBeCloseTo(56);
    expect(barWidth(10, 15)).toBe(8);
  });

  test("labels run from the first to the last, evenly", () => {
    expect(tickIndexes(53, 5)).toEqual([0, 13, 26, 39, 52]);
    expect(tickIndexes(3, 5)).toEqual([0, 1, 2]);
    expect(tickIndexes(1, 5)).toEqual([0]);
  });
});

describe("lines and bars", () => {
  test("days are put in order, whatever order they come in", () => {
    const plot = plotOf(
      chart({}),
      result(
        [day, rate],
        [
          ["2026-12-18", "129.31"],
          ["2026-12-11", 129.24],
        ],
      ),
    );
    expect(plot.xs.map((x) => x.label)).toEqual(["11 Dec 2026", "18 Dec 2026"]);
    expect(plot.series).toHaveLength(1);
    expect(plot.series[0]).toMatchObject({ name: "Mean", values: [129.24, 129.31] });
  });

  test("ticks are as short as the dates allow", () => {
    const shorts = (...days: string[]) =>
      plotOf(
        chart({}),
        result(
          [day, rate],
          days.map((x) => [x, 1]),
        ),
      ).xs.map((x) => x.short);
    expect(shorts("2026-12-11", "2026-12-18")).toEqual(["11 Dec", "18 Dec"]);
    expect(shorts("2026-11-01", "2026-12-01")).toEqual(["Nov 26", "Dec 26"]);
    expect(shorts("2025-01-01", "2026-01-01")).toEqual(["2025", "2026"]);
    expect(shorts("2020-05-04", "2026-12-18")).toEqual(["May 20", "Dec 26"]);
  });

  test("a column that tells lines apart makes one for each, with gaps where a day is missing", () => {
    const plot = plotOf(
      chart({ series: 2 }, 3),
      result(
        [day, rate, name],
        [
          ["2026-12-11", 1, "US dollar"],
          ["2026-12-18", 2, "US dollar"],
          ["2026-12-18", 3, "Euro"],
        ],
      ),
    );
    expect(plot.series.map(({ name, values }) => [name, values])).toEqual([
      ["Euro", [null, 3]],
      ["US dollar", [1, 2]],
    ]);
  });

  test("several figures make a line each", () => {
    const plot = plotOf(
      chart({ y: [1, 2] }, 3),
      result([day, rate, { ...rate, title: "Selling" }], [["2026-12-18", 1, 2]]),
    );
    expect(plot.series.map(({ name }) => name)).toEqual(["Mean", "Selling"]);
  });

  test("past eight series, totals fold into Other", () => {
    const rows = Array.from({ length: 10 }, (_, n) => ["2026-12-18", 10 - n, `Bank ${n}`]);
    const plot = plotOf(chart({ series: 2 }, 3, "sum"), result([day, rate, name], rows));
    expect(plot.series).toHaveLength(8);
    expect(plot.series.at(-1)).toMatchObject({ name: "Other", values: [3 + 2 + 1] });
    expect(plot.leftOut).toBe(0);
  });

  test("averages can't be added up, so the rest are left out and counted", () => {
    const rows = Array.from({ length: 10 }, (_, n) => ["2026-12-18", n, `Bank ${n}`]);
    const plot = plotOf(chart({ series: 2 }, 3, "avg"), result([day, rate, name], rows));
    expect(plot.series.map(({ name }) => name)).not.toContain("Other");
    expect(plot.series).toHaveLength(8);
    expect(plot.leftOut).toBe(2);
  });

  test("names stay in the order the query put them", () => {
    const plot = plotOf(
      chart({ chart: "bar" }),
      result(
        [name, rate],
        [
          ["Yen", 9],
          ["Euro", 3],
        ],
      ),
    );
    expect(plot.axis).toBe("names");
    expect(plot.xs.map((x) => x.label)).toEqual(["Yen", "Euro"]);
  });

  test("values are written as their column is", () => {
    const plot = plotOf(chart({}), result([day, rate], [["2026-12-18", 129.3]]));
    expect(plot.write(129.3)).toBe("129.30");
  });
});

test("a scatter chart has a point for each row with both figures", () => {
  const { points, xTitle, yTitle } = pointsOf(
    chart({ chart: "scatter", series: 2 }, 3),
    result(
      [rate, { ...rate, title: "Selling" }, name],
      [
        [1, 2, "Euro"],
        [null, 2, "Euro"],
      ],
    ),
  );
  expect(points).toEqual([{ x: 1, y: 2, series: "Euro" }]);
  expect([xTitle, yTitle]).toEqual(["Mean", "Selling"]);
});

test("a heat map has a cell for each pair, from the palest to the strongest", () => {
  const { xs, ys, cells } = cellsOf(
    chart({ chart: "heatmap", series: 2 }, 3),
    result(
      [day, rate, name],
      [
        ["2026-12-11", 1, "Euro"],
        ["2026-12-18", 5, "Yen"],
      ],
    ),
  );
  expect(xs.map((x) => x.label)).toEqual(["11 Dec 2026", "18 Dec 2026"]);
  expect(ys).toEqual(["Euro", "Yen"]);
  expect(cells.map(({ x, y, value, shade }) => [x, y, value, shade])).toEqual([
    [0, 0, 1, 1],
    [1, 1, 5, 5],
  ]);
});

describe("one figure", () => {
  const spec = statSpec.parse({ kind: "stat", query: asked(2), value: 1, time: 0 });

  test("is the latest, with how it changed since the one before", () => {
    const rows = [
      ["2026-12-18", "129.31"],
      ["2026-12-11", "129.33"],
      ["2026-12-04", "129.20"],
    ];
    expect(statOf(spec, result([day, rate], rows))).toMatchObject({
      value: "129.31",
      change: "−0.02",
      at: "18 Dec",
      history: [129.2, 129.33, 129.31],
    });
  });

  test("has no change on its own", () => {
    const count = statSpec.parse({ kind: "stat", query: asked(1), value: 0 });
    const found = statOf(count, result([{ ...rate, type: "integer", decimals: null }], [[1200]]));
    expect(found).toMatchObject({ value: "1,200", change: null, at: null, history: [] });
  });

  test("says so when there is nothing", () => {
    expect(statOf(spec, result([day, rate], []))).toMatchObject({ value: "—", change: null });
  });
});

test.each([
  [
    [129.2, 129.3, 129.4],
    ["129.2", "129.3", "129.4"],
  ],
  [
    [0, 0.5, 1],
    ["0.0", "0.5", "1.0"],
  ],
  [
    [0, 1_500_000, 3_000_000],
    ["0", "1.5M", "3M"],
  ],
])("grid lines are written as briefly as they stay clear: %j", (ticks, words) => {
  expect(writeTicks(ticks)).toEqual(words);
});

test("labels that would overlap are moved apart, within the plot", () => {
  expect(spread([10, 12, 50], 12, 60)).toEqual([10, 22, 50]);
  expect(spread([55, 58], 12, 60)).toEqual([48, 60]);
});
