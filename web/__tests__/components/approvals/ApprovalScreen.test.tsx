import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApprovalScreen } from "@/components/approvals/ApprovalScreen";
import { decide, getApproval } from "@/lib/api/approvals";
import { ApiError } from "@/lib/api/client";
import { getSettings } from "@/lib/api/settings";
import type { Operation, PreviewColumn } from "@/lib/types/approvals";
import { makeApproval, makeOperation, makeSettings, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/approvals");
vi.mock("@/lib/api/settings");
vi.mock("next/navigation", () => ({ usePathname: () => "/approvals", useRouter: () => ({}) }));

const id = uuid(90);
const column = (title: string, extra: Partial<PreviewColumn> = {}): PreviewColumn => ({
  title,
  description: `What ${title} means`,
  type: "string",
  format: null,
  sql_type: null,
  is_key: false,
  is_required: false,
  refers_to: null,
  ...extra,
});

const show = (...operations: Operation[]) => {
  vi.mocked(getApproval).mockResolvedValue(makeApproval({ operations }));
  renderAs("admin", <ApprovalScreen id={id} />);
};
const click = (name: string) => userEvent.click(screen.getByRole("button", { name }));

afterEach(() => {
  vi.useRealTimers();
});
beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(getSettings).mockResolvedValue(makeSettings());
});

test("a correction shows each value now, what it becomes and the difference", async () => {
  show(makeOperation());
  expect(
    await screen.findByRole("heading", {
      name: "Correct 4 rows in Exchange rates for 11 Dec 2026",
    }),
  ).toBeVisible();
  const row = within(screen.getByRole("rowheader", { name: "USD" }).closest("tr")!);
  expect(row.getByText("129.3100")).toBeVisible();
  expect(row.getByText("129.2875")).toBeVisible();
  expect(row.getByText("−0.0225")).toBeVisible();
  expect(screen.getByText("The new bulletin corrects last week's rate.")).toBeVisible();
  expect(screen.getByText("US dollar 129.2875")).toBeVisible();
  expect(screen.getByText(/Indicative exchange rates, page 2/)).toBeVisible();
  expect(screen.getByText(/The first of 4 rows/)).toBeVisible();
});

test("a new table shows its columns and who will see it", async () => {
  show(
    makeOperation({
      kind: "create_table",
      preview: {
        table_title: "Foreign exchange reserves",
        description: "Weekly reserves.",
        columns: [
          column("Week ending", { format: "date", is_key: true }),
          column("Usable reserves", { type: "number", sql_type: "NUMERIC(12,1)" }),
        ],
        sample: null,
        filters: null,
        values: null,
        count: null,
        is_revision: null,
      },
    }),
  );
  const row = within(
    (await screen.findByRole("rowheader", { name: /Usable reserves/ })).closest("tr")!,
  );
  expect(row.getByText("Number, 1 decimal")).toBeVisible();
  expect(await screen.findByText(/Hidden from explorers until you grant access/)).toBeVisible();
});

test("a changed column shows now and after, and what can't be converted", async () => {
  show(
    makeOperation({
      kind: "change_column",
      preview: {
        table_title: "Treasury bill auctions",
        column_title: "Amount accepted",
        before: column("Amount accepted"),
        after: column("Amount accepted", { type: "number", sql_type: "NUMERIC(14,2)" }),
        row_count: 1248,
        unconvertible: 2,
        sample: null,
        filters: null,
        values: null,
        count: null,
        is_revision: null,
      },
    }),
  );
  expect(
    await screen.findByRole("heading", { name: "Store “Amount accepted” as a number" }),
  ).toBeVisible();
  expect(screen.getByText("1,246 of 1,248 values convert cleanly")).toBeVisible();
  expect(screen.getByText(/2 values can't be converted/)).toBeVisible();
});

test("approving moves on to the next change, and the last one says the run carries on", async () => {
  const first = makeOperation();
  const second = makeOperation({ id: uuid(93), kind: "delete_rows", preview: { count: 2 } });
  show(first, second);
  vi.mocked(decide).mockResolvedValueOnce(
    makeApproval({ operations: [{ ...first, status: "approved" }, second] }),
  );
  await screen.findByText("0 of 2 decided");
  await click("Approve change");
  expect(decide).toHaveBeenCalledWith(id, uuid(91), { decision: "approve" });
  expect(
    await screen.findByRole("heading", { name: "Delete 2 rows from Exchange rates" }),
  ).toBeVisible();
  vi.mocked(decide).mockResolvedValueOnce(
    makeApproval({
      status: "decided",
      seconds_left: null,
      operations: [
        { ...first, status: "approved" },
        { ...second, status: "rejected" },
      ],
    }),
  );
  await click("Reject");
  expect(await screen.findByText("Both decided. The run is carrying on")).toBeVisible();
  expect(screen.getByRole("link", { name: "Watch the run" })).toHaveAttribute(
    "href",
    `/runs/${uuid(148)}`,
  );
  expect(screen.queryByRole("button", { name: "Approve change" })).not.toBeInTheDocument();
});

test("feedback needs words, and sends them", async () => {
  const operation = makeOperation();
  show(operation);
  await screen.findByText("0 of 1 decided");
  await click("Give feedback");
  await click("Send feedback");
  expect(decide).not.toHaveBeenCalled();
  expect(screen.getByLabelText(/Tell Fumbo what to do instead/)).toBeInvalid();
  await userEvent.type(screen.getByLabelText(/Tell Fumbo what to do instead/), "Only the dollar");
  vi.mocked(decide).mockResolvedValue(
    makeApproval({
      status: "decided",
      operations: [{ ...operation, status: "rejected", feedback: "Only the dollar" }],
    }),
  );
  await click("Send feedback");
  expect(decide).toHaveBeenCalledWith(id, uuid(91), {
    decision: "feedback",
    message: "Only the dollar",
  });
  expect(await screen.findByText("“Only the dollar”")).toBeVisible();
});

test("a change someone else decided first is read again", async () => {
  const operation = makeOperation();
  show(operation);
  await screen.findByText("0 of 1 decided");
  vi.mocked(decide).mockRejectedValue(
    new ApiError(409, "already_decided", "Someone has already decided this."),
  );
  vi.mocked(getApproval).mockResolvedValue(
    makeApproval({ status: "decided", operations: [{ ...operation, status: "approved" }] }),
  );
  await click("Reject");
  expect(await screen.findByText("Someone has already decided this.")).toBeVisible();
  await waitFor(() =>
    expect(screen.queryByRole("button", { name: "Reject" })).not.toBeInTheDocument(),
  );
});

test("one that timed out can't be decided any more", async () => {
  vi.mocked(getApproval).mockResolvedValue(
    makeApproval({
      status: "timed_out",
      seconds_left: null,
      operations: [makeOperation({ status: "timed_out" })],
    }),
  );
  renderAs("admin", <ApprovalScreen id={id} />);
  expect(await screen.findByText(/Nobody decided in time/)).toBeVisible();
  expect(screen.queryByRole("button", { name: "Approve change" })).not.toBeInTheDocument();
});

test("the change someone is reading stays when another admin decides it first", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const first = makeOperation();
  const second = makeOperation({ id: uuid(93), kind: "delete_rows", preview: { count: 2 } });
  show(first, second);
  await screen.findByText("0 of 2 decided");
  const reading = screen.getByRole("heading", { name: /^Correct 4 rows/ });
  vi.mocked(getApproval).mockResolvedValue(
    makeApproval({
      operations: [{ ...first, status: "approved", decided_by: "Brian Otieno" }, second],
    }),
  );
  await act(() => vi.advanceTimersByTimeAsync(11_000));
  expect(await screen.findByText("1 of 2 decided")).toBeVisible();
  expect(reading).toBeVisible();
  expect(screen.queryByRole("button", { name: "Approve change" })).not.toBeInTheDocument();
  await click("Next change");
  expect(screen.getByRole("heading", { name: "Delete 2 rows from Exchange rates" })).toBeVisible();
  expect(screen.getByRole("button", { name: "Approve change" })).toBeVisible();
});

test("a run cancelled after some were decided doesn't say nobody decided", async () => {
  vi.mocked(getApproval).mockResolvedValue(
    makeApproval({
      status: "cancelled",
      seconds_left: null,
      operations: [
        makeOperation({ status: "approved" }),
        makeOperation({ id: uuid(93), status: "cancelled" }),
      ],
    }),
  );
  renderAs("admin", <ApprovalScreen id={id} />);
  expect(
    await screen.findByText("The run was cancelled before everything was decided"),
  ).toBeVisible();
});
