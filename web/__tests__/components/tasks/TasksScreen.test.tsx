import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { TasksScreen } from "@/components/tasks/TasksScreen";
import { getUnhandledFiles, ignoreFile } from "@/lib/api/files";
import { getTasks } from "@/lib/api/tasks";
import { makeFile, makeTask, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/tasks");
vi.mock("@/lib/api/files");
vi.mock("next/navigation", () => ({ usePathname: () => "/tasks", useRouter: () => ({}) }));

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getTasks).mockResolvedValue([makeTask()]);
  vi.mocked(getUnhandledFiles).mockResolvedValue([]);
});

test("each task says what it reads, when, and how it last went", async () => {
  renderAs("admin", <TasksScreen />);
  const row = within((await screen.findByText("CBK weekly bulletin")).closest("tr")!);
  expect(row.getByText("www.centralbank.go.ke/weekly-bulletin")).toBeVisible();
  expect(row.getByText("Fridays at 15:30")).toBeVisible();
  expect(row.getByText("Fri 25 Dec 2026, 15:30 EAT")).toBeVisible();
  expect(row.getByText("Completed")).toBeVisible();
  expect(row.getByText("3 tables")).toBeVisible();
});

test("a task that is paused has no next run", async () => {
  vi.mocked(getTasks).mockResolvedValue([
    makeTask({ is_enabled: false, next_run_at: null, latest_run: null, table_count: 0 }),
  ]);
  renderAs("admin", <TasksScreen />);
  const row = within((await screen.findByText("CBK weekly bulletin")).closest("tr")!);
  expect(row.getByText("Paused")).toBeVisible();
  expect(row.getByText("Never run")).toBeVisible();
  expect(row.getByText("Nothing yet")).toBeVisible();
});

test("without tasks, it says how to start", async () => {
  vi.mocked(getTasks).mockResolvedValue([]);
  renderAs("admin", <TasksScreen />);
  expect(await screen.findByText("No tasks yet")).toBeVisible();
});

test("a new file that matches no task can be ignored", async () => {
  vi.mocked(getUnhandledFiles).mockResolvedValueOnce([makeFile()]).mockResolvedValue([]);
  vi.mocked(ignoreFile).mockResolvedValue(makeFile({ status: "ignored" }));
  renderAs("admin", <TasksScreen />);
  const file = within(
    await screen.findByRole("region", { name: "A new file in the watched folder matches no task" }),
  );
  expect(file.getByText("inbox/kra_revenue_q3_2026.pdf")).toBeVisible();
  expect(file.getByRole("link", { name: "Create a task for it" })).toHaveAttribute(
    "href",
    "/tasks/new?pattern=inbox%2Fkra_revenue_q3_2026.pdf",
  );
  await userEvent.click(file.getByRole("button", { name: "Ignore" }));
  expect(ignoreFile).toHaveBeenCalledWith(uuid(70));
  expect(await screen.findByText("File ignored.")).toBeVisible();
  expect(screen.queryByText("inbox/kra_revenue_q3_2026.pdf")).not.toBeInTheDocument();
});
