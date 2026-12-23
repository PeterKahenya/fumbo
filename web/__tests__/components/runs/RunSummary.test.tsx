import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { RunScreen } from "@/components/runs/RunScreen";
import { getApproval } from "@/lib/api/approvals";
import { ApiError } from "@/lib/api/client";
import { cancelRollback, confirmRollback, getRollback, planRollback } from "@/lib/api/rollbacks";
import { getRun, getRunEvents, rerun } from "@/lib/api/runs";
import {
  makeApproval,
  makeEvents,
  makeOperation,
  makeRollback,
  makeRun,
  uuid,
} from "../../fixtures";
import { renderAs } from "../../render";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/runs");
vi.mock("@/lib/api/approvals");
vi.mock("@/lib/api/rollbacks");
vi.mock("next/navigation", () => ({ usePathname: () => "/runs", useRouter: () => ({ push }) }));

const id = uuid(148);
const done = makeRun({
  summary: {
    source_unchanged: false,
    tables: [
      {
        table_id: uuid(30),
        title: "Exchange rates",
        change: null,
        columns: [],
        inserted: 62,
        updated: 4,
        deleted: 0,
        already_stored: 6,
      },
      {
        table_id: uuid(31),
        title: "Interbank rates",
        change: "created",
        columns: [{ title: "Volume traded", change: "created" }],
        inserted: 5,
        updated: 0,
        deleted: 0,
        already_stored: 0,
      },
    ],
    revisions: { applied: 4, rejected: 0, timed_out: 0 },
    declined: [],
  },
});

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getRun).mockResolvedValue(done);
  vi.mocked(getRunEvents).mockResolvedValue([]);
});

const open = () => {
  renderAs("admin", <RunScreen id={id} />);
  return screen.findByRole("heading", { name: "CBK weekly bulletin" });
};
const tile = (name: string) => screen.getByRole("group", { name });

test("a finished run says how much changed, table by table", async () => {
  await open();
  expect(
    screen.getByText(/Run #148 · Started by the schedule · Fri 18 Dec 2026, 15:30 EAT/),
  ).toBeVisible();
  expect(tile("Rows added")).toHaveTextContent("67");
  expect(tile("Rows updated")).toHaveTextContent("4");
  expect(tile("Already stored")).toHaveTextContent("6");
  expect(tile("Tables created")).toHaveTextContent("1");
  const row = within(screen.getByRole("rowheader", { name: "Interbank rates" }).closest("tr")!);
  expect(row.getByText("New table")).toBeVisible();
});

test("a source that hadn't changed is said", async () => {
  vi.mocked(getRun).mockResolvedValue({
    ...done,
    summary: { ...done.summary!, tables: [], source_unchanged: true },
  });
  await open();
  expect(screen.getByText(/hadn't changed since the last run/)).toBeVisible();
});

test("what people decided is quoted", async () => {
  vi.mocked(getRunEvents).mockResolvedValue(
    makeEvents(
      ["approval", { approval_id: uuid(90), status: "pending", operations: [{ id: uuid(91) }] }],
      ["approval", { approval_id: uuid(90), status: "decided", operations: [] }],
    ),
  );
  vi.mocked(getApproval).mockResolvedValue(
    makeApproval({
      status: "decided",
      operations: [
        makeOperation({
          status: "rejected",
          feedback: "Keep it.",
          decided_by: "Brian Otieno",
          decided_at: "2026-12-18T12:42:00Z",
        }),
      ],
    }),
  );
  await open();
  expect(await screen.findByText("“Keep it.”")).toBeVisible();
  expect(screen.getByText(/Brian Otieno · 15:42/)).toBeVisible();
  expect(getApproval).toHaveBeenCalledTimes(1);
});

test("a failed run says why and what it changed before it stopped", async () => {
  vi.mocked(getRun).mockResolvedValue({
    ...done,
    status: "failed",
    error: "The source page could not be reached.",
  });
  await open();
  expect(screen.getByText("The source page could not be reached.")).toBeVisible();
  expect(screen.getByText("Changes made before it stopped")).toBeVisible();
});

test("a run can be run again", async () => {
  vi.mocked(rerun).mockResolvedValue(makeRun({ id: uuid(149), number: 149, status: "queued" }));
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Re-run" }));
  expect(rerun).toHaveBeenCalledWith(id);
  expect(push).toHaveBeenCalledWith(`/runs/${uuid(149)}`);
});

test("rolling back shows what it undoes and what stays, and asks first", async () => {
  const plan = makeRollback({
    plan: {
      complete: false,
      reverts: [{ change: "insert_rows", table: "Exchange rates", column: null, count: 71 }],
      blocked: [
        {
          change: "add_column",
          table: "Interbank rates",
          column: "Volume traded",
          count: 1,
          run_id: uuid(149),
          run: "CBK weekly bulletin #149",
          reason: "It stored rows or values that need this.",
        },
      ],
      warnings: [],
    },
  });
  vi.mocked(planRollback).mockResolvedValue({ ...plan, status: "planning", plan: null });
  vi.mocked(getRollback).mockResolvedValue(plan);
  vi.mocked(confirmRollback).mockResolvedValue({ ...plan, status: "running" });
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Roll back run" }));
  const dialog = within(await screen.findByRole("dialog", { name: "Roll back run #148?" }));
  expect(await dialog.findByText("Remove the 71 rows it added to Exchange rates")).toBeVisible();
  expect(dialog.getByText(/1 change stays, because a later run needs it/)).toBeVisible();
  expect(dialog.getByRole("link", { name: "CBK weekly bulletin #149" })).toHaveAttribute(
    "href",
    `/runs/${uuid(149)}`,
  );
  const confirm = dialog.getByRole("button", { name: "Roll back run" });
  expect(confirm).toBeDisabled();
  await userEvent.click(dialog.getByRole("checkbox", { name: /I understand/ }));
  await userEvent.click(confirm);
  expect(confirmRollback).toHaveBeenCalledWith(uuid(95), "abc");
});

test("closing the plan drops the rollback", async () => {
  vi.mocked(planRollback).mockResolvedValue(makeRollback());
  vi.mocked(getRollback).mockResolvedValue(makeRollback());
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Roll back run" }));
  const dialog = within(await screen.findByRole("dialog"));
  await userEvent.click(await dialog.findByRole("button", { name: "Keep the data" }));
  expect(cancelRollback).toHaveBeenCalledWith(uuid(95));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("a plan that has changed is shown again before anything is undone", async () => {
  vi.mocked(planRollback).mockResolvedValue(makeRollback());
  vi.mocked(getRollback).mockResolvedValue(makeRollback());
  vi.mocked(confirmRollback).mockRejectedValue(
    new ApiError(409, "plan_changed", "What this rollback would undo has changed. Look again."),
  );
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Roll back run" }));
  const dialog = within(await screen.findByRole("dialog"));
  await userEvent.click(await dialog.findByRole("checkbox"));
  vi.mocked(getRollback).mockClear();
  await userEvent.click(dialog.getByRole("button", { name: "Roll back run" }));
  expect(await dialog.findByRole("alert")).toHaveTextContent("has changed. Look again.");
  expect(getRollback).toHaveBeenCalled();
  expect(dialog.getByRole("checkbox")).not.toBeChecked();
});

test("a rollback that is going says so", async () => {
  vi.mocked(getRun).mockResolvedValue({ ...done, rollback: { id: uuid(95), status: "running" } });
  vi.mocked(getRollback).mockResolvedValue(makeRollback({ status: "running" }));
  await open();
  expect(await screen.findByText("Rolling back")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Roll back run" })).not.toBeInTheDocument();
});

test("one that left something behind says what, and which run needs it", async () => {
  vi.mocked(getRun).mockResolvedValue({
    ...done,
    is_partly_rolled_back: true,
    rollback: { id: uuid(95), status: "completed" },
  });
  vi.mocked(getRollback).mockResolvedValue(
    makeRollback({
      status: "completed",
      confirmed_by: "Amina Wanjiru",
      finished_at: "2026-12-18T13:05:00Z",
      plan: {
        complete: false,
        reverts: [],
        blocked: [
          {
            change: "add_column",
            table: "Interbank rates",
            column: "Volume traded",
            count: 1,
            run_id: uuid(149),
            run: "CBK weekly bulletin #149",
            reason: "It stored rows or values that need this.",
          },
        ],
        warnings: [],
      },
    }),
  );
  await open();
  expect(await screen.findByText(/Partly rolled back by Amina Wanjiru/)).toBeVisible();
  expect(screen.getByText(/The Volume traded column of Interbank rates/)).toBeVisible();
  expect(screen.getByRole("link", { name: "CBK weekly bulletin #149" })).toBeVisible();
});

const going = makeRollback({ status: "running", confirmed_at: "2026-12-18T13:01:00Z" });

test("when a rollback ends, the run and its log are read again", async () => {
  const ref = { id: uuid(95), status: "running" } as const;
  vi.mocked(getRun).mockResolvedValue({ ...done, rollback: ref });
  vi.mocked(getRollback).mockResolvedValue(going);
  await open();
  await screen.findByText("Rolling back");
  vi.mocked(getRun).mockResolvedValue({
    ...done,
    status: "rolled_back",
    rollback: { ...ref, status: "completed" },
  });
  vi.mocked(getRollback).mockResolvedValue(makeRollback({ status: "completed" }));
  await waitFor(() => expect(getRunEvents).toHaveBeenCalledTimes(2), { timeout: 3_000 });
  expect(await screen.findAllByText(/^Rolled back/)).toHaveLength(2); // its status, and a banner
  expect(screen.queryByRole("button", { name: "Roll back run" })).not.toBeInTheDocument();
});

test("a confirmed rollback that would now do something else says nothing was undone", async () => {
  vi.mocked(getRun).mockResolvedValue({ ...done, rollback: { id: uuid(95), status: "running" } });
  vi.mocked(getRollback).mockResolvedValue(going);
  await open();
  await screen.findByText("Rolling back");
  vi.mocked(getRollback).mockResolvedValue(makeRollback());
  expect(
    await screen.findByText("The rollback isn't confirmed", {}, { timeout: 3_000 }),
  ).toBeVisible();
  expect(screen.getByText(/Nothing was undone/)).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Look again" }));
  expect(await screen.findByRole("dialog", { name: "Roll back run #148?" })).toBeVisible();
  expect(planRollback).not.toHaveBeenCalled();
});

test.each([
  ["cancelled", null, /Someone closed this rollback/],
  ["running", "2026-12-18T13:01:00Z", /already started/],
  ["completed", "2026-12-18T13:01:00Z", /already been rolled back/],
] as const)(
  "a rollback that is %s elsewhere is said in the plan",
  async (status, confirmed_at, words) => {
    vi.mocked(planRollback).mockResolvedValue(makeRollback());
    vi.mocked(getRollback).mockResolvedValue(makeRollback({ status, confirmed_at }));
    await open();
    await userEvent.click(screen.getByRole("button", { name: "Roll back run" }));
    const dialog = within(await screen.findByRole("dialog"));
    expect(await dialog.findByText(words)).toBeVisible();
    await userEvent.click(dialog.getByRole("button", { name: "Done" }));
    expect(cancelRollback).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  },
);

test("keeping the data when it's too late says so", async () => {
  vi.mocked(planRollback).mockResolvedValue(makeRollback());
  vi.mocked(getRollback).mockResolvedValue(makeRollback());
  vi.mocked(cancelRollback).mockRejectedValue(
    new ApiError(409, "already_confirmed", "This rollback has started."),
  );
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Roll back run" }));
  const dialog = within(await screen.findByRole("dialog"));
  await dialog.findByRole("checkbox");
  await userEvent.click(dialog.getByRole("button", { name: "Keep the data" }));
  expect(await dialog.findByText("This rollback has started.")).toBeVisible();
});
