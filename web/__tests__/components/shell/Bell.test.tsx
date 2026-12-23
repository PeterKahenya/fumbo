import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { Bell } from "@/components/shell/Bell";
import { getNotifications, getUnreadCount, markRead } from "@/lib/api/notifications";
import { makeNotification, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/notifications");

const failed = makeNotification({
  id: uuid(81),
  kind: "run_failed",
  title: "EPRA pump prices #88 failed",
  body: "The source page could not be reached.",
  approval_id: null,
  read_at: "2026-12-18T09:00:00Z",
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getUnreadCount).mockResolvedValue(1);
  vi.mocked(getNotifications).mockResolvedValue({
    notifications: [makeNotification(), failed],
    next: null,
  });
});

test("the bell says how many are new, and each leads to what it's about", async () => {
  renderAs("admin", <Bell />);
  await userEvent.click(await screen.findByRole("button", { name: "Notifications, 1 new" }));
  expect(await screen.findByRole("link", { name: /needs your decision/ })).toHaveAttribute(
    "href",
    `/approvals/${uuid(90)}`,
  );
  expect(screen.getByRole("link", { name: /EPRA pump prices/ })).toHaveAttribute(
    "href",
    `/runs/${uuid(148)}`,
  );
});

test("opening one marks it as read", async () => {
  renderAs("admin", <Bell />);
  await userEvent.click(await screen.findByRole("button", { name: "Notifications, 1 new" }));
  vi.mocked(getUnreadCount).mockResolvedValue(0);
  const link = await screen.findByRole("link", { name: /needs your decision/ });
  link.addEventListener("click", (event) => event.preventDefault());
  await userEvent.click(link);
  expect(markRead).toHaveBeenCalledWith(uuid(80));
  await waitFor(() => expect(screen.getByRole("button", { name: "Notifications" })).toBeVisible());
});

test("Escape closes the list and gives the focus back", async () => {
  renderAs("admin", <Bell />);
  const bell = await screen.findByRole("button", { name: "Notifications, 1 new" });
  await userEvent.click(bell);
  await screen.findByRole("link", { name: /EPRA/ });
  await userEvent.keyboard("{Escape}");
  expect(screen.queryByRole("link", { name: /EPRA/ })).not.toBeInTheDocument();
  expect(bell).toHaveFocus();
});

test("without any, it says so", async () => {
  vi.mocked(getUnreadCount).mockResolvedValue(0);
  vi.mocked(getNotifications).mockResolvedValue({ notifications: [], next: null });
  renderAs("admin", <Bell />);
  await userEvent.click(await screen.findByRole("button", { name: "Notifications" }));
  expect(await screen.findByText(/Nothing yet/)).toBeVisible();
});
