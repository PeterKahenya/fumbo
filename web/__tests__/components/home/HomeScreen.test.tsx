import { screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { HomeScreen } from "@/components/home/HomeScreen";
import { getWidgetData } from "@/lib/api/dashboards";
import { getHome } from "@/lib/api/home";
import {
  makeDashboard,
  makeHome,
  makeListedRun,
  makeResult,
  makeSignedInUser,
  uuid,
} from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/home");
vi.mock("@/lib/api/dashboards");
vi.mock("@/lib/api/data");
vi.mock("next/navigation", () => ({ usePathname: () => "/", useRouter: () => ({}) }));

const explorersHome = () => makeHome({ admin: undefined });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getHome).mockResolvedValue(makeHome());
  vi.mocked(getWidgetData).mockResolvedValue(makeResult());
});

test("people are greeted by their first name", async () => {
  renderAs("explorer", <HomeScreen />);
  expect(
    await screen.findByRole("heading", { name: /^Good (morning|afternoon|evening), Amina$/ }),
  ).toBeVisible();
});

test("someone without a name yet is greeted without their email", async () => {
  const user = makeSignedInUser("explorer", { name: "amina.wanjiru@example.com" });
  renderAs(user, <HomeScreen />);
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(
    /^Good (morning|afternoon|evening)$/,
  );
});

test("the chosen dashboard's charts are shown, with the way to it", async () => {
  renderAs("explorer", <HomeScreen />);
  expect(await screen.findByRole("heading", { name: "Mean rate over time" })).toBeVisible();
  expect(screen.getByRole("link", { name: "Open Macro weekly" })).toHaveAttribute(
    "href",
    `/dashboards/${uuid(300)}`,
  );
});

test("a run that is going shows how far it is, and leads to it", async () => {
  renderAs("admin", <HomeScreen />);
  const card = await screen.findByRole("link", { name: /CBK weekly bulletin is running/ });
  expect(card).toHaveAttribute("href", `/runs/${uuid(148)}`);
  expect(card).toHaveTextContent("Step 2 of 4 · Store the rates in exchange rates");
  expect(card).toHaveTextContent("Watch live");
});

test("a run without a plan yet is getting ready", async () => {
  const home = makeHome();
  home.admin!.active_runs[0]!.progress = null;
  vi.mocked(getHome).mockResolvedValue(home);
  renderAs("admin", <HomeScreen />);
  expect(await screen.findByRole("link", { name: /is running/ })).toHaveTextContent(
    "Getting ready",
  );
});

test("a run that waits is under approvals, not among those going", async () => {
  const home = makeHome();
  home.admin!.active_runs[0]!.run = makeListedRun({ status: "awaiting_approval" });
  vi.mocked(getHome).mockResolvedValue(home);
  renderAs("admin", <HomeScreen />);
  expect(await screen.findByRole("link", { name: /2 approvals waiting/ })).toBeVisible();
  expect(screen.queryByText(/is running/)).not.toBeInTheDocument();
});

test("approvals and files that wait lead to where they are handled", async () => {
  renderAs("admin", <HomeScreen />);
  const approvals = await screen.findByRole("link", { name: /2 approvals waiting/ });
  expect(approvals).toHaveAttribute("href", "/approvals");
  expect(approvals).toHaveTextContent("The first closes");
  const files = screen.getByRole("link", { name: /1 file matches no task/ });
  expect(files).toHaveAttribute("href", "/tasks");
  expect(files).toHaveTextContent("kra_revenue_q3_2026.pdf");
});

test("recently updated tables say what filled them and what changed", async () => {
  renderAs("admin", <HomeScreen />);
  const table = await screen.findByRole("table", { name: "Recently updated tables" });
  const row = within(table).getByRole("row", { name: /Exchange rates/ });
  expect(row).toHaveTextContent("CBK weekly bulletin");
  expect(row).toHaveTextContent("+62 rows · 4 updated");
  expect(within(row).getByRole("link", { name: "Exchange rates" })).toHaveAttribute(
    "href",
    `/visualize/${uuid(200)}`,
  );
});

test("admins see what happened lately", async () => {
  const home = makeHome();
  home.admin!.activity.push({
    ...home.admin!.activity[0]!,
    kind: "failed",
    detail: "The source page could not be reached",
  });
  vi.mocked(getHome).mockResolvedValue(home);
  renderAs("admin", <HomeScreen />);
  const activity = within(await screen.findByRole("region", { name: "Activity" }));
  expect(activity.getByText("CBK weekly bulletin #148 started")).toBeVisible();
  expect(activity.getByText("CBK weekly bulletin #148 failed")).toBeVisible();
  expect(activity.getByText("The source page could not be reached")).toBeVisible();
});

test("explorers see their dashboards and a way to ask, and nothing about runs", async () => {
  vi.mocked(getHome).mockResolvedValue(explorersHome());
  renderAs("explorer", <HomeScreen />);
  const own = within(await screen.findByRole("region", { name: "Your dashboards" }));
  expect(own.getByRole("link", { name: /Macro weekly/ })).toHaveTextContent(
    "Shared by Brian Otieno · 1 widget",
  );
  const ask = within(screen.getByRole("region", { name: "Ask about the data" }));
  expect(ask.getByRole("link", { name: "Ask a question" })).toHaveAttribute("href", "/interact");
  expect(screen.queryByText("Activity")).not.toBeInTheDocument();
  expect(screen.queryByText(/approval/)).not.toBeInTheDocument();
});

test("an admin without a home dashboard is told where to choose one", async () => {
  vi.mocked(getHome).mockResolvedValue(makeHome({ dashboard: null }));
  renderAs("admin", <HomeScreen />);
  expect(await screen.findByRole("link", { name: "Choose a dashboard" })).toHaveAttribute(
    "href",
    "/settings",
  );
});

test("with nothing stored yet, an explorer is told whom to ask", async () => {
  vi.mocked(getHome).mockResolvedValue(
    makeHome({ recent_tables: [], dashboards: [], dashboard: null, admin: undefined }),
  );
  renderAs("explorer", <HomeScreen />);
  expect(await screen.findByText("You can't see any data tables yet")).toBeVisible();
  expect(screen.getByText(/Ask an admin to give you access/)).toBeVisible();
});

test("only the first few dashboards are listed", async () => {
  const many = Array.from({ length: 9 }, (_, n) =>
    makeDashboard({ id: uuid(400 + n), title: `Desk ${n}` }),
  );
  vi.mocked(getHome).mockResolvedValue(makeHome({ dashboards: many, admin: undefined }));
  renderAs("explorer", <HomeScreen />);
  const own = within(await screen.findByRole("region", { name: "Your dashboards" }));
  expect(own.getAllByRole("link", { name: /^Desk/ })).toHaveLength(5);
  expect(own.getByRole("link", { name: "All dashboards" })).toHaveAttribute("href", "/dashboards");
});
