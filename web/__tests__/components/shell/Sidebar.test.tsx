import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { Sidebar } from "@/components/shell/Sidebar";
import { logout } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { getRuns } from "@/lib/api/runs";
import { goTo } from "@/lib/utils/navigate";
import { renderAs } from "../../render";

vi.mock("@/lib/api/auth");
vi.mock("@/lib/api/runs");
vi.mock("@/lib/utils/navigate");
vi.mock("next/navigation", () => ({ usePathname: () => "/settings" }));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getRuns).mockResolvedValue({ runs: [], counts: {}, next: null });
});

test("explorers see no admin section", () => {
  renderAs("explorer", <Sidebar />);
  expect(screen.queryByText("ADMIN")).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Settings" })).not.toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
});

test("admins see the admin section, without Users", () => {
  renderAs("admin", <Sidebar />);
  expect(screen.getByText("ADMIN")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Settings" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
});

test("the superuser also sees Users", () => {
  renderAs("superuser", <Sidebar />);
  expect(screen.getByRole("link", { name: "Users" })).toHaveAttribute("href", "/users");
});

test("the page someone is on is marked", () => {
  renderAs("superuser", <Sidebar />);
  expect(screen.getByRole("link", { name: "Settings" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Users" })).not.toHaveAttribute("aria-current");
});

test("it says who is signed in and in which role", () => {
  renderAs("superuser", <Sidebar />);
  expect(screen.getByText("Amina Wanjiru")).toBeInTheDocument();
  expect(screen.getByText("Superuser")).toBeInTheDocument();
});

test("everyone can change the theme beside signing out", () => {
  renderAs("explorer", <Sidebar />);
  expect(screen.getByRole("button", { name: "Use light theme" })).toBeVisible();
});

test("signing out ends the session and leads to signing in", async () => {
  renderAs("explorer", <Sidebar />);
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(logout).toHaveBeenCalled();
  expect(goTo).toHaveBeenCalledWith("/login");
});

test("someone who couldn't be signed out stays, and hears that they're still signed in", async () => {
  vi.mocked(logout).mockRejectedValueOnce(
    new ApiError(0, "unreachable", "Fumbo can't be reached."),
  );
  renderAs("explorer", <Sidebar />);
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByText(/You're still signed in/)).toBeVisible();
  expect(goTo).not.toHaveBeenCalled();
});

test("admins see how many runs are live and how many wait for them", async () => {
  vi.mocked(getRuns).mockResolvedValue({
    runs: [],
    counts: { running: 1, awaiting_approval: 2, completed: 40 },
    next: null,
  });
  renderAs("admin", <Sidebar />);
  expect(await screen.findByRole("link", { name: /Runs\s*1 live/ })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Approvals\s*2 waiting/ })).toBeInTheDocument();
});

test("explorers' pages never ask about runs", () => {
  renderAs("explorer", <Sidebar />);
  expect(getRuns).not.toHaveBeenCalled();
});

test("everyone finds the data tables, dashboards and Ask, and admins the access to them", () => {
  const { unmount } = renderAs("explorer", <Sidebar />);
  expect(screen.getByRole("link", { name: "Data tables" })).toHaveAttribute("href", "/visualize");
  expect(screen.getByRole("link", { name: "Dashboards" })).toHaveAttribute("href", "/dashboards");
  expect(screen.getByRole("link", { name: "Ask" })).toHaveAttribute("href", "/interact");
  expect(screen.queryByRole("link", { name: "Access" })).not.toBeInTheDocument();
  unmount();
  renderAs("admin", <Sidebar />);
  expect(screen.getByRole("link", { name: "Access" })).toHaveAttribute("href", "/access");
});
