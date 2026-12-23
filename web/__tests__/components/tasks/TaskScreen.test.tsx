import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { TaskScreen } from "@/components/tasks/TaskScreen";
import { getTables } from "@/lib/api/catalogue";
import { ApiError } from "@/lib/api/client";
import { getRuns } from "@/lib/api/runs";
import { getSettings } from "@/lib/api/settings";
import { changeTask, deleteTask, getTask, runTask } from "@/lib/api/tasks";
import { makeListedRun, makeRun, makeSettings, makeTask, uuid, makeTable } from "../../fixtures";
import { renderAs } from "../../render";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/tasks");
vi.mock("@/lib/api/runs");
vi.mock("@/lib/api/settings");
vi.mock("@/lib/api/catalogue");
vi.mock("next/navigation", () => ({ usePathname: () => "/tasks", useRouter: () => ({ push }) }));

const id = uuid(50);
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getTables).mockResolvedValue([makeTable()]);
  vi.mocked(getTask).mockResolvedValue(makeTask());
  vi.mocked(getSettings).mockResolvedValue(makeSettings());
  vi.mocked(getRuns).mockResolvedValue({
    runs: [makeListedRun()],
    counts: { completed: 48, failed: 2 },
    next: null,
  });
});

test("a task shows its source, its schedule and its runs", async () => {
  renderAs("admin", <TaskScreen id={id} />);
  expect(await screen.findByRole("heading", { name: "CBK weekly bulletin" })).toBeVisible();
  expect(screen.getByText("Task · created 2 Jan 2026 by Amina Wanjiru")).toBeVisible();
  expect(
    screen.getByRole("link", { name: "www.centralbank.go.ke/weekly-bulletin" }),
  ).toHaveAttribute("rel", "noreferrer");
  expect(screen.getByText("Fridays at 15:30")).toBeVisible();
  expect(screen.getByText("Use the mean rate.")).toBeVisible();
  expect(await screen.findByRole("link", { name: "#148" })).toHaveAttribute(
    "href",
    `/runs/${uuid(148)}`,
  );
  expect(screen.getByRole("img", { name: /Rows added per run/ })).toBeVisible();
  expect(screen.getByRole("link", { name: "All 50 runs" })).toBeVisible();
});

test("a run can be started now", async () => {
  vi.mocked(runTask).mockResolvedValue(makeRun({ status: "queued" }));
  renderAs("admin", <TaskScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Run now" }));
  expect(runTask).toHaveBeenCalledWith(id);
  expect(push).toHaveBeenCalledWith(`/runs/${uuid(148)}`);
});

test("a task that waits for files can't be run by hand", async () => {
  vi.mocked(getTask).mockResolvedValue(
    makeTask({
      source: "watched",
      source_url: null,
      watch_pattern: "cbk/*.pdf",
      trigger: "file_arrival",
      cron: null,
      next_run_at: null,
    }),
  );
  renderAs("admin", <TaskScreen id={id} />);
  expect(await screen.findByText("cbk/*.pdf")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Run now" })).not.toBeInTheDocument();
});

test("a task can be paused and started again", async () => {
  vi.mocked(changeTask).mockResolvedValue(makeTask({ is_enabled: false, next_run_at: null }));
  renderAs("admin", <TaskScreen id={id} />);
  await userEvent.click(await screen.findByRole("switch", { name: "Runs on its schedule" }));
  expect(changeTask).toHaveBeenCalledWith(id, { is_enabled: false });
  expect(await screen.findByText("Paused")).toBeVisible();
});

test("deleting says what stays, and which run finishes first", async () => {
  vi.mocked(getTask).mockResolvedValue(
    makeTask({ latest_run: { id: uuid(148), number: 148, status: "running" } }),
  );
  renderAs("admin", <TaskScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Delete" }));
  const dialog = within(screen.getByRole("dialog", { name: "Delete this task?" }));
  expect(dialog.getByText(/all the data it stored stay exactly as they are/)).toBeVisible();
  expect(dialog.getByText(/The run in progress \(#148\) finishes first/)).toBeVisible();
  await userEvent.click(dialog.getByRole("button", { name: "Delete task" }));
  expect(deleteTask).toHaveBeenCalledWith(id);
  expect(push).toHaveBeenCalledWith("/tasks");
});

test("deleting says which waiting runs are cancelled, and which one goes on", async () => {
  vi.mocked(getRuns).mockResolvedValue({
    runs: [
      makeListedRun({ id: uuid(150), number: 150, status: "queued" }),
      makeListedRun({ id: uuid(149), number: 149, status: "running" }),
    ],
    counts: { completed: 48, queued: 1, running: 1 },
    next: null,
  });
  renderAs("admin", <TaskScreen id={id} />);
  await screen.findByRole("link", { name: "#150" });
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/The run that is waiting to start is cancelled/)).toBeVisible();
  expect(dialog.getByText(/The run in progress \(#149\) finishes first/)).toBeVisible();
});

test("editing starts from what's stored", async () => {
  vi.mocked(changeTask).mockResolvedValue(makeTask({ name: "Weekly bulletin" }));
  renderAs("admin", <TaskScreen id={id} />);
  await userEvent.click(await screen.findByRole("button", { name: "Edit" }));
  const name = screen.getByLabelText("Name");
  expect(name).toHaveValue("CBK weekly bulletin");
  await userEvent.clear(name);
  await userEvent.type(name, "Weekly bulletin");
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(changeTask).toHaveBeenCalledWith(
    id,
    expect.objectContaining({ name: "Weekly bulletin", cron: "30 15 * * 5" }),
  );
  expect(await screen.findByRole("heading", { name: "Weekly bulletin" })).toBeVisible();
});

test("a task that is gone says so", async () => {
  vi.mocked(getTask).mockRejectedValue(new ApiError(404, "not_found", "That task doesn't exist."));
  renderAs("admin", <TaskScreen id={id} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("That task doesn't exist.");
});

test("the tables a task fills are listed", async () => {
  renderAs("admin", <TaskScreen id={id} />);
  expect(await screen.findByRole("link", { name: "Exchange rates" })).toHaveAttribute(
    "href",
    `/visualize/${uuid(200)}`,
  );
  expect(getTables).toHaveBeenCalledWith({ taskId: id });
});
