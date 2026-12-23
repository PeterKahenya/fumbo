import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { AccessScreen } from "@/components/access/AccessScreen";
import { getAccess, setAccess } from "@/lib/api/access";
import { getTables, setVisibility } from "@/lib/api/catalogue";
import { ApiError } from "@/lib/api/client";
import { getSettings } from "@/lib/api/settings";
import { makeExplorer, makeSettings, makeTable, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/access");
vi.mock("@/lib/api/catalogue");
vi.mock("@/lib/api/settings");
vi.mock("next/navigation", () => ({ usePathname: () => "/access", useRouter: () => ({}) }));

const rates = makeTable();
const debt = makeTable({ id: uuid(220), title: "Domestic debt", visibility: "granted" });
const grace = makeExplorer();
const david = makeExplorer({
  id: uuid(4),
  name: "David Kamau",
  email: "david.kamau@example.com",
  table_ids: [debt.id],
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getAccess).mockResolvedValue([grace, david]);
  vi.mocked(getTables).mockResolvedValue([rates, debt]);
  vi.mocked(getSettings).mockResolvedValue(makeSettings());
  vi.mocked(setAccess).mockImplementation(async (id) => makeExplorer({ id }));
  vi.mocked(setVisibility).mockResolvedValue(debt);
});

const box = (person: string, table: string) =>
  screen.findByRole("checkbox", { name: `${person} can see ${table}` });

test("explorers are listed against tables, with how many each sees", async () => {
  renderAs("admin", <AccessScreen />);
  expect(await box("Grace Njeri", "Exchange rates")).toBeChecked();
  expect(await box("Grace Njeri", "Exchange rates")).toBeDisabled(); // everyone sees it
  expect(await box("Grace Njeri", "Domestic debt")).not.toBeChecked();
  expect(await box("David Kamau", "Domestic debt")).toBeChecked();
  const row = within(screen.getByRole("rowheader", { name: /David Kamau/ }).closest("tr")!);
  expect(row.getByText("2 of 2")).toBeVisible();
  expect(screen.getByRole("link", { name: "New tables: hidden until granted" })).toBeVisible();
});

test("changes wait to be saved together, and only what changed is sent", async () => {
  renderAs("admin", <AccessScreen />);
  await userEvent.click(await box("Grace Njeri", "Domestic debt"));
  await userEvent.click(
    screen.getByRole("switch", { name: "Every explorer can see Exchange rates" }),
  );
  expect(screen.getByText("2 unsaved changes")).toBeVisible();
  expect(setAccess).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Save access" }));
  expect(setVisibility).toHaveBeenCalledExactlyOnceWith(rates.id, "granted");
  expect(setAccess).toHaveBeenCalledExactlyOnceWith(grace.id, [debt.id]);
  expect(await screen.findByText("Access saved.")).toBeVisible();
});

test("changes can be dropped", async () => {
  renderAs("admin", <AccessScreen />);
  await userEvent.click(await box("David Kamau", "Domestic debt"));
  await userEvent.click(screen.getByRole("button", { name: "Discard" }));
  expect(await box("David Kamau", "Domestic debt")).toBeChecked();
  expect(screen.queryByText(/unsaved/)).not.toBeInTheDocument();
});

test("a refusal keeps the changes and says what went wrong", async () => {
  vi.mocked(setAccess).mockRejectedValue(
    new ApiError(404, "not_found", "There's no such explorer."),
  );
  renderAs("admin", <AccessScreen />);
  await userEvent.click(await box("Grace Njeri", "Domestic debt"));
  await userEvent.click(screen.getByRole("button", { name: "Save access" }));
  expect(await screen.findByText("There's no such explorer.")).toBeVisible();
  expect(await box("Grace Njeri", "Domestic debt")).toBeChecked();
});

test("without explorers or tables, it says what is missing", async () => {
  vi.mocked(getAccess).mockResolvedValue([]);
  renderAs("admin", <AccessScreen />);
  expect(await screen.findByText("No explorers yet")).toBeVisible();
});

test("saving doesn't give back what another admin took away meanwhile", async () => {
  const auctions = makeTable({ id: uuid(210), title: "Auctions", visibility: "granted" });
  vi.mocked(getTables).mockResolvedValue([rates, debt, auctions]);
  renderAs("admin", <AccessScreen />);
  await userEvent.click(await box("David Kamau", "Auctions"));
  vi.mocked(getAccess).mockResolvedValue([grace, { ...david, table_ids: [] }]);
  await userEvent.click(screen.getByRole("button", { name: "Save access" }));
  expect(setAccess).toHaveBeenCalledExactlyOnceWith(david.id, [auctions.id]);
});
