import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { TableScreen } from "@/components/catalogue/TableScreen";
import { getTable, getTableHistory, getTableView } from "@/lib/api/catalogue";
import { ApiError } from "@/lib/api/client";
import { addWidget, createDashboard, getDashboards, getWidgetData } from "@/lib/api/dashboards";
import { getProvenance, getRows, queryData } from "@/lib/api/data";
import {
  lineSpec,
  makeDashboard,
  makeProvenance,
  makeResult,
  makeRowPage,
  makeTable,
  makeTableHistory,
  makeWidget,
  uuid,
} from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/catalogue");
vi.mock("@/lib/api/dashboards");
vi.mock("@/lib/api/data");
vi.mock("next/navigation", () => ({ usePathname: () => "/visualize", useRouter: () => ({}) }));

const id = uuid(200);
const related = {
  id: uuid(210),
  title: "Interbank rates",
  description: "What banks charge each other.",
  direction: "referred_by" as const,
  column_title: "Date",
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getTable).mockResolvedValue(makeTable({ related: [related] }));
  vi.mocked(getTableView).mockResolvedValue(makeDashboard({ table_id: id }));
  vi.mocked(getTableHistory).mockResolvedValue(makeTableHistory());
  vi.mocked(getWidgetData).mockResolvedValue(makeResult());
  vi.mocked(getRows).mockResolvedValue(makeRowPage());
  vi.mocked(getProvenance).mockResolvedValue(makeProvenance());
  vi.mocked(getDashboards).mockResolvedValue([]);
  vi.mocked(queryData).mockResolvedValue(makeResult({ rows: [] }));
});

const openTab = async (name: string) => userEvent.click(await screen.findByRole("tab", { name }));

test("the header says what the table holds, what fills it and what it's linked to", async () => {
  renderAs("admin", <TableScreen id={id} />);
  expect(await screen.findByRole("heading", { name: "Exchange rates" })).toBeVisible();
  expect(screen.getByText("Daily indicative rates of the Kenya shilling.")).toBeVisible();
  const facts = within(screen.getByRole("list", { name: "About this table" }));
  expect(facts.getByText("18,204 rows")).toBeVisible();
  expect(facts.getByText("3 columns")).toBeVisible();
  expect(facts.getByRole("link", { name: "CBK weekly bulletin" })).toHaveAttribute(
    "href",
    `/tasks/${uuid(50)}`,
  );
  expect(facts.getByRole("link", { name: "Interbank rates" })).toHaveAttribute(
    "href",
    `/visualize/${uuid(210)}`,
  );
});

test("the overview starts with what Fumbo picked, and the related tables", async () => {
  renderAs("explorer", <TableScreen id={id} />);
  expect(
    await screen.findByText(/Fumbo picked these views for the data in this table/),
  ).toBeVisible();
  expect(await screen.findByRole("img", { name: /^Mean rate over time/ })).toBeInTheDocument();
  const tables = within(screen.getByRole("region", { name: "Related tables" }));
  expect(tables.getByText("linked by Date")).toBeVisible();
});

test("while Fumbo picks the views, it says so", async () => {
  vi.mocked(getTableView).mockReturnValue(new Promise(() => {}));
  renderAs("explorer", <TableScreen id={id} />);
  expect(await screen.findByText("Fumbo is choosing charts that suit this table")).toBeVisible();
});

test("a table someone may not see isn't found", async () => {
  vi.mocked(getTable).mockRejectedValue(new ApiError(404, "not_found", "There's no such table."));
  renderAs("explorer", <TableScreen id={id} />);
  expect(await screen.findByText("There's no such table.")).toBeVisible();
});

test("rows are read page by page, with figures on the right", async () => {
  vi.mocked(getRows).mockImplementation(async (_, before) =>
    before
      ? makeRowPage({ rows: [{ id: 3, values: ["2026-12-04", "Yen", "0.8300"] }] })
      : makeRowPage({ next: 11 }),
  );
  renderAs("explorer", <TableScreen id={id} />);
  await openTab("Rows");
  expect((await screen.findByText("129.3100")).closest("td")).toHaveClass("num");
  expect(screen.getByText("Rows 1–2 of 18,204, newest first")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Next page" }));
  expect(await screen.findByText("Yen")).toBeVisible();
  expect(getRows).toHaveBeenLastCalledWith(id, 11, expect.any(Number));
  await userEvent.click(screen.getByRole("button", { name: "Previous page" }));
  expect(await screen.findByText("US dollar")).toBeVisible();
});

test("clicking a value says where it came from, with a link to the run for admins", async () => {
  vi.mocked(getProvenance).mockResolvedValue(
    makeProvenance({ pending_revision: { approval_id: uuid(90), value: "129.3500" } }),
  );
  renderAs("admin", <TableScreen id={id} />);
  await openTab("Rows");
  await userEvent.click(await screen.findByText("129.3100"));
  expect(getProvenance).toHaveBeenCalledWith(id, 12, uuid(203));
  const tip = within(await screen.findByRole("dialog", { name: "Where this value came from" }));
  expect(await tip.findByText("Indicative exchange rates, page 2")).toBeVisible();
  expect(tip.getByText("Mean · Exchange rates")).toBeVisible();
  expect(tip.getByText("https://www.centralbank.go.ke/weekly-bulletin")).toBeVisible();
  expect(tip.getByText("Retrieved 11 Dec 2026 15:30 EAT")).toBeVisible();
  expect(tip.getByRole("link", { name: "CBK weekly bulletin #147" })).toHaveAttribute(
    "href",
    `/runs/${uuid(147)}`,
  );
  expect(tip.getByText(/A new value waits for approval: 129.3500/)).toBeVisible();
  expect(tip.getByRole("link", { name: "Review the change" })).toHaveAttribute(
    "href",
    `/approvals/${uuid(90)}`,
  );
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("explorers read the same, without a link to the run", async () => {
  vi.mocked(getProvenance).mockResolvedValue(makeProvenance({ is_revised: true }));
  renderAs("explorer", <TableScreen id={id} />);
  await openTab("Rows");
  await userEvent.click(await screen.findByText("129.3100"));
  const tip = within(await screen.findByRole("dialog", { name: "Where this value came from" }));
  expect(await tip.findByText(/CBK weekly bulletin #147/)).toBeVisible();
  expect(tip.getByText("Corrected by a later source")).toBeVisible();
  expect(tip.queryByRole("link")).not.toBeInTheDocument();
});

test("the keyboard moves between values, and focusing one opens it", async () => {
  renderAs("explorer", <TableScreen id={id} />);
  await openTab("Rows");
  const first = (await screen.findAllByText("11 Dec 2026"))[0]!.closest("td")!;
  first.focus();
  await userEvent.keyboard("{ArrowRight}{ArrowDown}");
  expect(screen.getByText("Euro").closest("td")).toHaveFocus();
  await waitFor(() => expect(getProvenance).toHaveBeenLastCalledWith(id, 11, uuid(202)));
});

test("columns are described in words, and admins see which run added each", async () => {
  const { unmount } = renderAs("admin", <TableScreen id={id} />);
  await openTab("Columns");
  const row = within((await screen.findByRole("rowheader", { name: "Mean" })).closest("tr")!);
  expect(row.getByText("Number, 4 decimals")).toBeVisible();
  expect(row.getByText("The average of buying and selling.")).toBeVisible();
  expect(await row.findByRole("link", { name: "#147" })).toBeVisible();
  unmount();
  renderAs("explorer", <TableScreen id={id} />);
  await openTab("Columns");
  expect(screen.queryByRole("columnheader", { name: "Added by" })).not.toBeInTheDocument();
});

test("the history says what each run did, for admins only", async () => {
  const { unmount } = renderAs("admin", <TableScreen id={id} />);
  await openTab("History");
  expect(await screen.findByText("+62 rows · 4 updated")).toBeVisible();
  const old = within(screen.getByRole("link", { name: "#36" }).closest("tr")!);
  expect(old.getByText("Added the column Mean")).toBeVisible();
  expect(old.getByText("Rolled back")).toBeVisible();
  unmount();
  vi.clearAllMocks();
  renderAs("explorer", <TableScreen id={id} />);
  await screen.findByRole("tab", { name: "Rows" });
  expect(screen.queryByRole("tab", { name: "History" })).not.toBeInTheDocument();
  expect(getTableHistory).not.toHaveBeenCalled();
});

test("Fumbo's views can be put on a new dashboard", async () => {
  vi.mocked(getTableView).mockResolvedValue(
    makeDashboard({ widgets: [makeWidget(), makeWidget({ id: uuid(302), title: "Rows" })] }),
  );
  vi.mocked(createDashboard).mockResolvedValue(makeDashboard({ title: "FX desk", widgets: [] }));
  vi.mocked(addWidget).mockResolvedValue(makeWidget());
  renderAs("explorer", <TableScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Add to a dashboard" }));
  const dialog = within(screen.getByRole("dialog"));
  await userEvent.click(await dialog.findByRole("checkbox", { name: "Mean rate over time" }));
  await userEvent.type(dialog.getByLabelText("Name of the new dashboard"), "FX desk");
  await userEvent.click(dialog.getByRole("button", { name: "Add 1 view" }));
  expect(createDashboard).toHaveBeenCalledWith("FX desk");
  expect(addWidget).toHaveBeenCalledExactlyOnceWith(uuid(300), {
    title: "Mean rate over time",
    spec: expect.objectContaining({ kind: lineSpec.kind }),
  });
  expect(await screen.findByText("Added to FX desk.")).toBeVisible();
});

test("a question about the table can be asked from its page", async () => {
  renderAs("explorer", <TableScreen id={uuid(200)} />);
  expect(await screen.findByRole("link", { name: "Ask about this table" })).toHaveAttribute(
    "href",
    `/interact?table=${uuid(200)}`,
  );
});

test("trying again adds only what is missing, to the dashboard that was made", async () => {
  vi.mocked(getTableView).mockResolvedValue(
    makeDashboard({ widgets: [makeWidget(), makeWidget({ id: uuid(302), title: "Lowest rate" })] }),
  );
  vi.mocked(createDashboard).mockResolvedValue(makeDashboard({ title: "FX desk", widgets: [] }));
  vi.mocked(addWidget)
    .mockResolvedValueOnce(makeWidget())
    .mockRejectedValueOnce(new ApiError(0, "unreachable", "No connection."))
    .mockResolvedValue(makeWidget());
  renderAs("explorer", <TableScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Add to a dashboard" }));
  const dialog = within(screen.getByRole("dialog"));
  await userEvent.click(await dialog.findByRole("checkbox", { name: "Mean rate over time" }));
  await userEvent.click(dialog.getByRole("checkbox", { name: "Lowest rate" }));
  await userEvent.type(dialog.getByLabelText("Name of the new dashboard"), "FX desk");
  await userEvent.click(dialog.getByRole("button", { name: "Add 2 views" }));
  expect(await dialog.findByText("No connection.")).toBeVisible();
  await userEvent.click(dialog.getByRole("button", { name: "Add 1 view" }));
  expect(await screen.findByText("Added to FX desk.")).toBeVisible();
  expect(createDashboard).toHaveBeenCalledOnce();
  expect(vi.mocked(addWidget).mock.calls.map(([, widget]) => widget.title)).toEqual([
    "Mean rate over time",
    "Lowest rate",
    "Lowest rate",
  ]);
});
