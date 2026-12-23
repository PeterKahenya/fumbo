import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { RunsScreen } from "@/components/runs/RunsScreen";
import { getRuns } from "@/lib/api/runs";
import { makeListedRun, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/runs");
vi.mock("next/navigation", () => ({ usePathname: () => "/runs", useRouter: () => ({}) }));

const failed = makeListedRun({ id: uuid(88), number: 88, status: "failed", trigger: "rerun" });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getRuns).mockResolvedValue({
    runs: [makeListedRun(), failed],
    counts: { completed: 48, failed: 2 },
    next: null,
  });
});

test("every run says how it went and what changed", async () => {
  renderAs("admin", <RunsScreen />);
  const row = within((await screen.findByRole("rowheader", { name: "#148" })).closest("tr")!);
  expect(row.getByText("Completed")).toBeVisible();
  expect(row.getByText("2m 14s")).toBeVisible();
  expect(row.getByText("+71 rows · 4 updated · 1 change to a table")).toBeVisible();
  expect(row.getByText("Schedule")).toBeVisible();
});

test("runs are filtered by status, with how many each has", async () => {
  renderAs("admin", <RunsScreen />);
  expect(await screen.findByRole("radio", { name: "All 50" })).toBeChecked();
  await userEvent.click(screen.getByRole("radio", { name: "Failed 2" }));
  expect(getRuns).toHaveBeenLastCalledWith(expect.objectContaining({ statuses: ["failed"] }));
});

test("older runs are read when asked for", async () => {
  vi.mocked(getRuns)
    .mockResolvedValueOnce({ runs: [makeListedRun()], counts: { completed: 2 }, next: uuid(148) })
    .mockImplementation(async ({ before } = {}) =>
      before
        ? { runs: [failed], counts: {}, next: null }
        : { runs: [makeListedRun()], counts: { completed: 2 }, next: uuid(148) },
    );
  renderAs("admin", <RunsScreen />);
  await userEvent.click(await screen.findByRole("button", { name: "Show older runs" }));
  expect(await screen.findByRole("rowheader", { name: "#88" })).toBeVisible();
  expect(screen.getByRole("rowheader", { name: "#148" })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Show older runs" })).not.toBeInTheDocument();
});

test("without any runs, it says when they come", async () => {
  vi.mocked(getRuns).mockResolvedValue({ runs: [], counts: {}, next: null });
  renderAs("admin", <RunsScreen />);
  expect(await screen.findByText("No runs yet")).toBeVisible();
  expect(screen.getByText("Runs appear here when a task starts.")).toBeVisible();
});
