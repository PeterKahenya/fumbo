import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { Sidebar } from "@/components/shell/Sidebar";
import { logout } from "@/lib/api/auth";
import { goTo } from "@/lib/utils/navigate";
import { renderAs } from "../../render";

vi.mock("@/lib/api/auth");
vi.mock("@/lib/utils/navigate");
vi.mock("next/navigation", () => ({ usePathname: () => "/settings" }));

beforeEach(() => vi.clearAllMocks());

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

test("signing out ends the session and leads to signing in", async () => {
  renderAs("explorer", <Sidebar />);
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(logout).toHaveBeenCalled();
  expect(goTo).toHaveBeenCalledWith("/login");
});
