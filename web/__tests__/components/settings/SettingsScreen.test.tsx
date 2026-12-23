import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { SettingsScreen } from "@/components/settings/SettingsScreen";
import { getDashboards } from "@/lib/api/dashboards";
import { ApiError } from "@/lib/api/client";
import { changeSettings, getSettings } from "@/lib/api/settings";
import { makeSettings, makeDashboard, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/settings");
vi.mock("@/lib/api/dashboards");
vi.mock("next/navigation", () => ({ usePathname: () => "/settings", useRouter: () => ({}) }));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getDashboards).mockResolvedValue([
    makeDashboard({ title: "FX desk" }),
    makeDashboard({ id: uuid(310), scope: "shared" }),
  ]);
  vi.mocked(getSettings).mockResolvedValue(makeSettings());
});

test("it says who changed the settings last, and when", async () => {
  renderAs("admin", <SettingsScreen />);
  expect(
    await screen.findByText(
      "These apply to everyone. Last changed by Amina Wanjiru on 2 Jan 2026.",
    ),
  ).toBeVisible();
});

test("only the superuser sees the sign-up switch", async () => {
  const name = "Let people create their own accounts";
  const { unmount } = renderAs("admin", <SettingsScreen />);
  await screen.findByRole("switch", { name: "A run fails" });
  expect(screen.queryByRole("switch", { name })).not.toBeInTheDocument();
  unmount();
  renderAs("superuser", <SettingsScreen />);
  expect(await screen.findByRole("switch", { name })).toHaveAttribute("aria-checked", "true");
});

test("only what changed is saved, and a message says so", async () => {
  vi.mocked(changeSettings).mockResolvedValue(makeSettings({ email_on_run_failed: false }));
  renderAs("admin", <SettingsScreen />);
  const email = await screen.findByRole("switch", { name: "A run fails" });
  expect(screen.queryByRole("button", { name: "Save settings" })).not.toBeInTheDocument();
  await userEvent.click(email);
  expect(email).toHaveAttribute("aria-checked", "false");
  await userEvent.click(screen.getByRole("radio", { name: "15 minutes" }));
  await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
  expect(changeSettings).toHaveBeenCalledWith({
    email_on_run_failed: false,
    watch_interval_seconds: 900,
  });
  expect(await screen.findByRole("status")).toHaveTextContent("Settings saved.");
  expect(screen.queryByRole("button", { name: "Save settings" })).not.toBeInTheDocument();
});

test("changes can be discarded", async () => {
  renderAs("admin", <SettingsScreen />);
  await userEvent.click(await screen.findByRole("radio", { name: "24 hours" }));
  await userEvent.click(screen.getByRole("button", { name: "Discard" }));
  expect(screen.getByRole("radio", { name: "1 hour", checked: true })).toBeInTheDocument();
  expect(screen.queryByText("Unsaved changes")).not.toBeInTheDocument();
});

test("a value set some other way is still shown", async () => {
  vi.mocked(getSettings).mockResolvedValue(makeSettings({ watch_interval_seconds: 15 }));
  renderAs("admin", <SettingsScreen />);
  expect(await screen.findByRole("radio", { name: "15 seconds" })).toBeChecked();
});

test("a refusal keeps the changes and says why", async () => {
  vi.mocked(changeSettings).mockRejectedValue(new ApiError(409, "changed", "Try again."));
  renderAs("admin", <SettingsScreen />);
  await userEvent.click(await screen.findByRole("switch", { name: "A run fails" }));
  await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Try again.");
  expect(screen.getByText("Unsaved changes")).toBeVisible();
});

test("admins choose which shared dashboard leads Home", async () => {
  vi.mocked(changeSettings).mockResolvedValue(makeSettings({ home_dashboard_id: uuid(310) }));
  renderAs("admin", <SettingsScreen />);
  const choice = await screen.findByLabelText("Dashboard on Home");
  await screen.findByRole("option", { name: "Macro weekly" });
  expect(screen.queryByRole("option", { name: "FX desk" })).not.toBeInTheDocument();
  await userEvent.selectOptions(choice, "Macro weekly");
  await userEvent.click(screen.getByRole("button", { name: "Save settings" }));
  expect(changeSettings).toHaveBeenCalledWith({ home_dashboard_id: uuid(310) });
});
