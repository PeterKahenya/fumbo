import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { WidgetCard } from "@/components/dashboards/WidgetCard";
import { ApiError } from "@/lib/api/client";
import { getRows } from "@/lib/api/data";
import { lineSpec, makeResult, makeRowPage, rateSpec, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/data");

const none = { data: undefined, error: undefined, onRetry: vi.fn() };
const ready = { ...none, data: makeResult() };

beforeEach(() => vi.clearAllMocks());

test("a widget this page doesn't know is replaced by a plain notice", () => {
  renderAs("explorer", <WidgetCard title="Pie" spec={{ kind: "pie" }} {...none} />);
  expect(screen.getByRole("heading", { name: "Pie" })).toBeVisible();
  expect(screen.getByText("This can't be shown. Remove it, or add it again.")).toBeVisible();
});

test("a widget waits for its figures, and says when they can't be read", async () => {
  const problem = new ApiError(422, "column_gone", "A column this uses doesn't exist any more.");
  const card = (state: object) => <WidgetCard title="Rates" spec={lineSpec} {...none} {...state} />;
  const { unmount } = renderAs("explorer", card({}));
  expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
  unmount();
  renderAs("explorer", card({ error: problem }));
  expect(screen.getByRole("alert")).toHaveTextContent(problem.message);
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(none.onRetry).toHaveBeenCalledOnce();
});

test("a chart is shown as a table and back", async () => {
  renderAs("explorer", <WidgetCard title="Rates" spec={lineSpec} {...ready} />);
  await userEvent.click(screen.getByRole("button", { name: "Show as a table" }));
  expect(screen.getByRole("table", { name: "Rates" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Show as a chart" }));
  expect(screen.getByRole("img", { name: /^Rates/ })).toBeInTheDocument();
});

test("a figure comes with its change, its day and what it is", () => {
  const result = makeResult({
    columns: makeResult().columns.slice(0, 2),
    rows: [
      ["2026-12-11", "129.3300"],
      ["2026-12-18", "129.3100"],
    ],
  });
  renderAs("explorer", <WidgetCard title="US dollar" spec={rateSpec} {...ready} data={result} />);
  expect(screen.getByRole("group", { name: "US dollar" })).toHaveTextContent("129.3100");
  expect(screen.getByText("↘ −0.0200")).toHaveAccessibleName("down 0.0200");
  expect(screen.getByText("Mean rate · 18 Dec")).toBeVisible();
});

test("a note is text and never markup", () => {
  const note = { kind: "text", text: "Rates are <b>the bank's</b> own." };
  renderAs("explorer", <WidgetCard title="Note" spec={note} {...none} />);
  expect(screen.getByText("Rates are <b>the bank's</b> own.")).toBeVisible();
});

test("a whole table is read by itself", async () => {
  vi.mocked(getRows).mockResolvedValue(makeRowPage());
  const spec = { kind: "raw_rows", table_id: uuid(200) };
  renderAs("explorer", <WidgetCard title="Rows" spec={spec} {...none} />);
  expect(await screen.findByText("US dollar")).toBeVisible();
  expect(getRows).toHaveBeenCalledWith(uuid(200), undefined, expect.any(Number));
});
