import { screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { GeneratedPart } from "@/components/generated/registry";
import { getPartData } from "@/lib/api/conversations";
import { answerParts, lineSpec, makeResult, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/conversations");

const M = uuid(502);
const CANT = "This part of the answer can't be shown.";
const show = (part: unknown) =>
  renderAs("explorer", <GeneratedPart part={part} messageId={M} onPin={() => {}} />);
const ui = (component: string, rest: object) => ({
  kind: "ui",
  index: 0,
  tables: [],
  component,
  ...rest,
});
const items = [
  { label: "Start of 2026", value: "129.42", detail: "2 Jan" },
  { label: "Latest", value: "129.24", detail: "11 Dec" },
];

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getPartData).mockResolvedValue(makeResult());
});

test.each(["MetricCard", "Comparison"])("%s shows figures side by side", (component) => {
  show(ui(component, { title: "The shilling", items }));
  expect(screen.getByText("The shilling")).toBeVisible();
  const latest = within(screen.getByRole("group", { name: "Latest" }));
  expect(latest.getByText("129.24")).toBeVisible();
  expect(latest.getByText("11 Dec")).toBeVisible();
});

test("Timeline shows what happened in order", () => {
  show(ui("Timeline", { title: null, items }));
  const [first, second] = screen.getAllByRole("listitem");
  expect(first).toHaveTextContent("Start of 2026129.422 Jan");
  expect(second).toHaveTextContent("Latest");
});

test("KeyValueList pairs names with values", () => {
  show(ui("KeyValueList", { title: null, items }));
  expect(screen.getAllByRole("term").map((term) => term.textContent)).toEqual([
    "Start of 2026",
    "Latest",
  ]);
});

test("Callout stands out from the text", () => {
  show(ui("Callout", { text: "The December figures are **provisional**.", tone: "warning" }));
  expect(screen.getByRole("note")).toHaveTextContent("The December figures are provisional.");
});

test("a chart reads its data now, and can be pinned", async () => {
  show(answerParts[1]);
  expect(screen.getByRole("heading", { name: "KES per US dollar, 2026" })).toBeVisible();
  expect(await screen.findByRole("img")).toBeVisible();
  expect(getPartData).toHaveBeenCalledWith(M, 1);
  expect(screen.getByRole("button", { name: "Pin to dashboard" })).toBeVisible();
});

test("a table shows rows", async () => {
  show({
    kind: "table",
    index: 1,
    tables: [],
    title: "Rates",
    spec: { kind: "table", query: lineSpec.query },
  });
  expect(await screen.findByRole("table", { name: "Rates" })).toBeVisible();
});

test("text is formatted, and nothing in it is live", () => {
  show({
    kind: "text",
    index: 0,
    tables: [],
    text: 'Up <script>alert(1)</script><img src="x"> ![pixel](https://example.com/p.png) [here](https://example.com) **a lot**',
  });
  expect(screen.getByText("a lot").tagName).toBe("STRONG");
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
  expect(screen.queryByRole("img")).not.toBeInTheDocument();
  expect(document.querySelector("script")).toBeNull();
});

test("a notice is Fumbo's own words", () => {
  show({ kind: "notice", index: 0, tables: [], text: "Fumbo has no answer." });
  expect(screen.getByText("Fumbo has no answer.")).toBeVisible();
});

test.each([
  ["a component nobody knows", ui("Iframe", { items })],
  ["wrong contents", ui("MetricCard", { items: "129.42" })],
  ["no items", ui("Timeline", { items: [] })],
  ["a chart that can't be drawn", { ...answerParts[1], spec: { kind: "chart", chart: "pie" } }],
  ["a kind nobody knows", { kind: "html", html: "<b>hi</b>" }],
  ["nothing", null],
])("%s becomes a notice", (_, part) => {
  show(part);
  expect(screen.getByText(CANT)).toBeVisible();
  expect(getPartData).not.toHaveBeenCalled();
});
