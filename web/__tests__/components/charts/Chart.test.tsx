import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import { Chart } from "@/components/charts/Chart";
import { chartSpec } from "@/lib/types/widgets";
import { lineSpec, makeResult } from "../../fixtures";

const spec = (extra: object = {}) => chartSpec.parse({ ...lineSpec, ...extra });
const one = { series: null };
const [day, mean, currency] = makeResult().columns as [never, never, never];

test("two or more lines get a legend, and one doesn't", () => {
  const { rerender } = render(<Chart title="Rates" spec={spec()} result={makeResult()} />);
  const legend = within(screen.getByRole("list", { name: "Legend" }));
  expect(legend.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "Euro",
    "US dollar",
  ]);
  rerender(<Chart title="Rates" spec={spec(one)} result={makeResult()} />);
  expect(screen.queryByRole("list", { name: "Legend" })).not.toBeInTheDocument();
});

test("a chart says what it shows, and labels each line's last value", () => {
  render(<Chart title="Rates" spec={spec()} result={makeResult()} />);
  const chart = screen.getByRole("img", {
    name: "Rates. Line chart from 11 Dec 2026 to 18 Dec 2026. Latest: Euro 151.4022, US dollar 129.3100",
  });
  expect(within(chart).getByText("151.4022")).toBeInTheDocument();
  expect(within(chart).getByText("129.3100")).toBeInTheDocument();
  expect(chart.querySelectorAll("path[data-series]")).toHaveLength(2);
});

test("pointing at a line chart shows every value of that day", () => {
  render(<Chart title="Rates" spec={spec()} result={makeResult()} />);
  expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
  fireEvent.pointerMove(screen.getByRole("img"), { clientX: 600, clientY: 50 });
  const tip = screen.getByRole("tooltip");
  expect(tip).toHaveTextContent("18 Dec 2026");
  expect(tip).toHaveTextContent("Euro151.4022");
  expect(tip).toHaveTextContent("US dollar129.3100");
  fireEvent.pointerLeave(screen.getByRole("img"));
  expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
});

test("bars over time have a mark each, and pointing at one names it", () => {
  render(<Chart title="Rates" spec={spec({ chart: "bar", ...one })} result={makeResult()} />);
  expect(screen.getByRole("img").querySelectorAll("[data-bar]")).toHaveLength(2);
  fireEvent.pointerMove(screen.getByRole("img"), { clientX: 600, clientY: 50 });
  expect(screen.getByRole("tooltip")).toHaveTextContent("18 Dec 2026");
});

test("bars of names are listed with their figures", () => {
  const result = makeResult({
    columns: [currency, mean],
    rows: [
      ["Euro", "151.4"],
      ["US dollar", "129.31"],
    ],
  });
  render(<Chart title="Rates" spec={spec({ chart: "bar", ...one })} result={result} />);
  const items = within(screen.getByRole("list", { name: "Rates" })).getAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual(["Euro151.4000", "US dollar129.3100"]);
});

test("a scatter chart names both of its axes and shows a dot for each row", () => {
  const result = makeResult({
    columns: [mean, { ...(mean as object), title: "Selling" } as never],
    rows: [
      [1, 2],
      [2, 3],
    ],
  });
  render(<Chart title="Pairs" spec={spec({ chart: "scatter", ...one })} result={result} />);
  const chart = screen.getByRole("img", {
    name: "Pairs. Scatter chart of Selling by Mean, 2 points",
  });
  expect(chart.querySelectorAll("circle")).toHaveLength(2);
  expect(within(chart).getByText("Selling")).toBeInTheDocument();
});

test("a heat map says what each cell is worth", () => {
  render(<Chart title="Heat" spec={spec({ chart: "heatmap" })} result={makeResult()} />);
  expect(screen.getByTitle("Euro, 18 Dec 2026: 151.4022")).toBeInTheDocument();
  expect(screen.getByText("129.3100 to 151.4022")).toBeInTheDocument();
});

test("a chart can be read as a table", async () => {
  render(<Chart title="Rates" spec={spec()} result={makeResult()} isTable />);
  const table = screen.getByRole("table", { name: "Rates" });
  expect(
    within(table)
      .getAllByRole("columnheader")
      .map((head) => head.textContent),
  ).toEqual(["Date", "Mean", "Currency"]);
  expect(within(table).getAllByRole("row")).toHaveLength(5);
  await userEvent.hover(table); // nothing to point at
  expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
});

test("without any rows, it says so", () => {
  render(<Chart title="Rates" spec={spec()} result={makeResult({ rows: [] })} />);
  expect(screen.getByText("No figures for this time range.")).toBeVisible();
});

test.each(["line", "scatter", "heatmap"])("a %s chart of empty values says so too", (chart) => {
  const rows = [["2026-12-11", null, "Euro"]];
  render(<Chart title="Rates" spec={spec({ chart })} result={makeResult({ rows })} />);
  expect(screen.getByText("No figures for this time range.")).toBeVisible();
});

test("lines there is no room for are counted", () => {
  const rows = Array.from({ length: 10 }, (_, n) => ["2026-12-18", n + 1, `Bank ${n}`]);
  render(
    <Chart
      title="Rates"
      spec={spec()}
      result={makeResult({ columns: [day, mean, currency], rows })}
    />,
  );
  expect(
    screen.getByText("2 more aren't drawn. Show it as a table to see them all."),
  ).toBeVisible();
});
