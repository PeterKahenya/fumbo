import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { DashboardScreen } from "@/components/dashboards/DashboardScreen";
import { getTables, getTableView } from "@/lib/api/catalogue";
import {
  addWidget,
  changeDashboard,
  deleteDashboard,
  getDashboard,
  getWidgetData,
  publishDashboard,
  removeWidget,
  unpublishDashboard,
} from "@/lib/api/dashboards";
import { useDashboardStore } from "@/lib/stores/dashboard-store";
import { makeDashboard, makeResult, makeTable, makeWidget, uuid } from "../../fixtures";
import { renderAs } from "../../render";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/dashboards");
vi.mock("@/lib/api/catalogue");
vi.mock("@/lib/api/data");
vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboards",
  useRouter: () => ({ push }),
}));

const id = uuid(300);
const shared = makeDashboard({ scope: "shared", author: "Brian Otieno" });

beforeEach(() => {
  vi.clearAllMocks();
  useDashboardStore.getState().forget();
  vi.mocked(getDashboard).mockResolvedValue(makeDashboard());
  vi.mocked(getWidgetData).mockResolvedValue(makeResult());
  vi.mocked(changeDashboard).mockImplementation(async (_, change) =>
    makeDashboard({ title: change.title ?? "Macro weekly" }),
  );
});

test("a shared dashboard says whose it is, and explorers can't change it", async () => {
  vi.mocked(getDashboard).mockResolvedValue({ ...shared, can_edit: false, hidden_widget_count: 1 });
  renderAs("explorer", <DashboardScreen id={id} />);
  expect(await screen.findByRole("heading", { name: "Macro weekly" })).toBeVisible();
  expect(screen.getByText("Shared with everyone")).toBeVisible();
  expect(screen.getByText("By Brian Otieno · updated 11 Dec")).toBeVisible();
  expect(
    screen.getByText("1 widget isn't shown because it uses a table you can't see."),
  ).toBeVisible();
  expect(screen.queryByRole("button", { name: "Edit layout" })).not.toBeInTheDocument();
  expect(screen.queryByRole("switch")).not.toBeInTheDocument();
});

test("another time range is read without changing the dashboard", async () => {
  renderAs("explorer", <DashboardScreen id={id} />);
  await userEvent.click(await screen.findByRole("radio", { name: "3M" }));
  await waitFor(() => expect(getWidgetData).toHaveBeenLastCalledWith(id, uuid(301), "3m"));
  expect(changeDashboard).not.toHaveBeenCalled();
});

test("while editing, the time range is kept for the dashboard", async () => {
  renderAs("explorer", <DashboardScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit layout" }));
  await userEvent.click(screen.getByRole("radio", { name: "1Y" }));
  expect(changeDashboard).toHaveBeenCalledWith(id, { time_range: "1y" });
});

test("widgets are moved and resized from the keyboard, and saved when done", async () => {
  renderAs("explorer", <DashboardScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit layout" }));
  screen.getByRole("button", { name: /^Move Mean rate over time/ }).focus();
  await userEvent.keyboard("{ArrowRight}{ArrowRight}{Shift>}{ArrowLeft}{ArrowDown}{/Shift}");
  await userEvent.click(screen.getByRole("button", { name: "Done" }));
  expect(changeDashboard).toHaveBeenCalledWith(id, {
    layout: [{ id: uuid(301), x: 2, y: 0, w: 5, h: 6 }],
  });
  expect(await screen.findByText("Layout saved.")).toBeVisible();
});

test("a widget is removed while editing", async () => {
  renderAs("explorer", <DashboardScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit layout" }));
  vi.mocked(getDashboard).mockResolvedValue(makeDashboard({ widgets: [] }));
  await userEvent.click(screen.getByRole("button", { name: "Remove Mean rate over time" }));
  expect(removeWidget).toHaveBeenCalledWith(id, uuid(301));
  expect(await screen.findByText("Nothing on this dashboard yet")).toBeVisible();
});

test("a widget that came from an answer says so", async () => {
  vi.mocked(getDashboard).mockResolvedValue(
    makeDashboard({ widgets: [makeWidget({ origin: "pinned_answer" })] }),
  );
  renderAs("explorer", <DashboardScreen id={id} />);
  expect(await screen.findByText("Pinned from Ask")).toBeVisible();
});

test("views of a table are added to it", async () => {
  vi.mocked(getTables).mockResolvedValue([makeTable()]);
  vi.mocked(getTableView).mockResolvedValue(
    makeDashboard({ widgets: [makeWidget({ title: "Rate by currency" })] }),
  );
  vi.mocked(addWidget).mockResolvedValue(makeWidget());
  renderAs("explorer", <DashboardScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit layout" }));
  await userEvent.click(screen.getByRole("button", { name: "Add a chart or table" }));
  const dialog = within(screen.getByRole("dialog"));
  await dialog.findByRole("option", { name: "Exchange rates" });
  await userEvent.selectOptions(dialog.getByLabelText("Data table"), "Exchange rates");
  await userEvent.click(await dialog.findByRole("checkbox", { name: "Rate by currency" }));
  await userEvent.click(dialog.getByRole("checkbox", { name: "All its rows" }));
  await userEvent.click(dialog.getByRole("button", { name: "Add 2 views" }));
  expect(addWidget).toHaveBeenCalledTimes(2);
  expect(addWidget).toHaveBeenLastCalledWith(id, {
    title: "Exchange rates",
    spec: { kind: "raw_rows", table_id: uuid(200) },
  });
});

test("admins share their dashboard with everyone, and take it back", async () => {
  vi.mocked(publishDashboard).mockResolvedValue(shared);
  renderAs("admin", <DashboardScreen id={id} />);
  await userEvent.click(await screen.findByRole("switch", { name: "Shared" }));
  expect(publishDashboard).toHaveBeenCalledWith(id);
  expect(
    await screen.findByText("Shared. Everyone sees it, limited to the tables they can access."),
  ).toBeVisible();
  vi.mocked(getDashboard).mockResolvedValue(makeDashboard());
  await userEvent.click(screen.getByRole("switch", { name: "Shared" }));
  expect(unpublishDashboard).toHaveBeenCalledWith(id);
  expect(await screen.findByText("Not shared any more. Only its author sees it.")).toBeVisible();
});

test("a dashboard is renamed, and deleted after asking", async () => {
  renderAs("explorer", <DashboardScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit layout" }));
  const name = screen.getByLabelText("Name of this dashboard");
  await userEvent.clear(name);
  await userEvent.type(name, "FX desk{Enter}");
  expect(changeDashboard).toHaveBeenCalledWith(id, { title: "FX desk" });
  await userEvent.click(screen.getByRole("button", { name: "Delete dashboard" }));
  const dialog = within(screen.getByRole("dialog", { name: "Delete this dashboard?" }));
  await userEvent.click(dialog.getByRole("button", { name: "Delete dashboard" }));
  expect(deleteDashboard).toHaveBeenCalledWith(id);
  await waitFor(() => expect(push).toHaveBeenCalledWith("/dashboards"));
});
