import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { DashboardsScreen } from "@/components/dashboards/DashboardsScreen";
import { createDashboard, getDashboards } from "@/lib/api/dashboards";
import { makeDashboard, makeWidget, uuid } from "../../fixtures";
import { renderAs } from "../../render";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/dashboards");
vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboards",
  useRouter: () => ({ push }),
}));

const pinned = makeWidget({ id: uuid(303), origin: "pinned_answer" });
const mine = makeDashboard({ title: "My dashboard", widgets: [makeWidget(), pinned] });
const shared = makeDashboard({
  id: uuid(310),
  title: "Macro weekly",
  scope: "shared",
  author: "Brian Otieno",
});
const view = makeDashboard({ id: uuid(311), title: "Exchange rates", table_id: uuid(200) });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getDashboards).mockResolvedValue([mine, view, shared]);
});

test("shared dashboards and one's own are apart, without the views of tables", async () => {
  renderAs("explorer", <DashboardsScreen />);
  const everyone = within(await screen.findByRole("region", { name: "Shared with everyone" }));
  const link = everyone.getByRole("link", { name: /Macro weekly/ });
  expect(link).toHaveAttribute("href", `/dashboards/${uuid(310)}`);
  expect(link).toHaveTextContent("By Brian Otieno");
  const own = within(screen.getByRole("region", { name: "Yours" }));
  expect(own.getByRole("link", { name: /My dashboard/ })).toHaveTextContent(
    "2 widgets · 1 pinned from Ask",
  );
  expect(screen.queryByRole("link", { name: /Exchange rates/ })).not.toBeInTheDocument();
});

test("a new dashboard starts empty, ready to fill", async () => {
  vi.mocked(createDashboard).mockResolvedValue(mine);
  renderAs("explorer", <DashboardsScreen />);
  await userEvent.click(await screen.findByRole("button", { name: "New dashboard" }));
  const dialog = within(screen.getByRole("dialog", { name: "New dashboard" }));
  await userEvent.click(dialog.getByRole("button", { name: "Create dashboard" }));
  expect(dialog.getByText("Give the dashboard a name.")).toBeVisible();
  await userEvent.type(dialog.getByLabelText("Name"), "FX desk");
  await userEvent.click(dialog.getByRole("button", { name: "Create dashboard" }));
  expect(createDashboard).toHaveBeenCalledWith("FX desk");
  expect(push).toHaveBeenCalledWith(`/dashboards/${uuid(300)}`);
});

test("without any, it says what belongs here", async () => {
  vi.mocked(getDashboards).mockResolvedValue([]);
  renderAs("explorer", <DashboardsScreen />);
  expect(await screen.findByText("You have no dashboards yet")).toBeVisible();
  expect(screen.getByText("Nothing is shared yet. Admins can publish theirs.")).toBeVisible();
});
