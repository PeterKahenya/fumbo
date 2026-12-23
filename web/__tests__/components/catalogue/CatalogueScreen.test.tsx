import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { CatalogueScreen } from "@/components/catalogue/CatalogueScreen";
import { getTable, getTables } from "@/lib/api/catalogue";
import { queryData } from "@/lib/api/data";
import { makeResult, makeTable, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/catalogue");
vi.mock("@/lib/api/data");
vi.mock("next/navigation", () => ({ usePathname: () => "/visualize", useRouter: () => ({}) }));

const rates = makeTable();
const prices = makeTable({
  id: uuid(210),
  title: "Consumer price index",
  description: "Monthly index by division.",
  visibility: "granted",
  filled_by: [{ id: uuid(51), name: "KNBS CPI release" }],
  row_count: 1_920,
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getTables).mockImplementation(async ({ q } = {}) =>
    q ? [rates, prices].filter(({ title }) => title.toLowerCase().includes(q)) : [rates, prices],
  );
  vi.mocked(getTable).mockResolvedValue(rates);
  vi.mocked(queryData).mockResolvedValue(
    makeResult({
      columns: makeResult().columns.slice(0, 2),
      rows: [
        ["2026-11-01", 129.2],
        ["2026-12-01", 129.3],
      ],
    }),
  );
});

test("each table has a card with what it holds, what fills it and how much there is", async () => {
  renderAs("admin", <CatalogueScreen />);
  const card = await screen.findByRole("link", { name: /Exchange rates/ });
  expect(card).toHaveAttribute("href", `/visualize/${uuid(200)}`);
  expect(card).toHaveTextContent("Daily indicative rates of the Kenya shilling.");
  expect(card).toHaveTextContent("Filled by CBK weekly bulletin");
  expect(card).toHaveTextContent("18,204 rows");
  expect(card).toHaveTextContent("3 columns");
  expect(card).toHaveTextContent("Updated 11 Dec");
  expect(await screen.findAllByTestId("sparkline")).toHaveLength(2);
});

test("searching asks for the tables that match, and says when none do", async () => {
  renderAs("explorer", <CatalogueScreen />);
  await screen.findByRole("link", { name: /Exchange rates/ });
  const search = screen.getByRole("searchbox", { name: "Search data tables" });
  await userEvent.type(search, "price");
  await waitFor(() =>
    expect(screen.queryByRole("link", { name: /Exchange rates/ })).not.toBeInTheDocument(),
  );
  expect(getTables).toHaveBeenLastCalledWith({ q: "price" });
  expect(screen.getByText(/1 shown/)).toBeVisible();
  await userEvent.type(search, "zzz");
  expect(await screen.findByText(/No tables match “pricezzz”/)).toBeVisible();
});

test("tables are narrowed to those one task fills", async () => {
  renderAs("explorer", <CatalogueScreen />);
  await userEvent.click(await screen.findByRole("radio", { name: "KNBS CPI release" }));
  expect(screen.queryByRole("link", { name: /Exchange rates/ })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Consumer price index/ })).toBeVisible();
});

test("the cards can be shown as a list", async () => {
  renderAs("explorer", <CatalogueScreen />);
  await userEvent.click(await screen.findByRole("radio", { name: "List" }));
  const row = within(screen.getByRole("rowheader", { name: "Exchange rates" }).closest("tr")!);
  expect(row.getByText("18,204")).toBeVisible();
});

test("only admins hear which tables are hidden, and can manage access", async () => {
  const { unmount } = renderAs("admin", <CatalogueScreen />);
  expect(await screen.findByText("Hidden from explorers")).toBeVisible();
  expect(screen.getByRole("link", { name: "Manage access" })).toHaveAttribute("href", "/access");
  unmount();
  vi.mocked(getTables).mockResolvedValue([{ ...rates, visibility: null }]);
  renderAs("explorer", <CatalogueScreen />);
  expect(await screen.findByText("Need another table? Ask an admin for access.")).toBeVisible();
  expect(screen.queryByText("Hidden from explorers")).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Manage access" })).not.toBeInTheDocument();
});

test("without any tables, it says how to get them", async () => {
  vi.mocked(getTables).mockResolvedValue([]);
  const { unmount } = renderAs("admin", <CatalogueScreen />);
  expect(
    await screen.findByText("Fumbo creates tables as it reads. Add a task to start."),
  ).toBeVisible();
  unmount();
  renderAs("explorer", <CatalogueScreen />);
  expect(await screen.findByText("Ask an admin to give you access to one.")).toBeVisible();
});
