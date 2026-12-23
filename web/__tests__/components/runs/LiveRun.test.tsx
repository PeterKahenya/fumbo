import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test, vi } from "vitest";
import { RunScreen } from "@/components/runs/RunScreen";
import { getApproval } from "@/lib/api/approvals";
import { cancelRun, getRun, getRunEvents, getStoredRows } from "@/lib/api/runs";
import { FakeEventSource } from "../../fake-event-source";
import { makeApproval, makeEvents, makeRun, uuid } from "../../fixtures";
import { renderAs } from "../../render";

vi.mock("@/lib/api/runs");
vi.mock("@/lib/api/approvals");
vi.mock("next/navigation", () => ({ usePathname: () => "/runs", useRouter: () => ({}) }));

const id = uuid(148);
const running = makeRun({ status: "running", finished_at: null });

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal("EventSource", FakeEventSource);
  // Typing letter by letter is only for show.
  vi.stubGlobal("matchMedia", () => ({
    matches: true,
    addEventListener() {},
    removeEventListener() {},
  }));
  vi.mocked(getRun).mockResolvedValue(running);
  vi.mocked(getStoredRows).mockResolvedValue([]);
  vi.mocked(getRunEvents).mockResolvedValue([]);
});

async function open(): Promise<FakeEventSource> {
  renderAs("admin", <RunScreen id={id} />);
  await screen.findByText("Now");
  return FakeEventSource.latest;
}

test("a run is followed as it goes: what it's doing, its plan, its log and its counts", async () => {
  const stream = await open();
  stream.send(
    ...makeEvents(
      ["status", { status: "running" }],
      [
        "plan",
        {
          steps: [
            { content: "Read the rates", status: "completed" },
            { content: "Store the rates", status: "in_progress" },
          ],
        },
      ],
      ["values", { table: "exchange_rates", section: 1, new: 62, already_stored: 4 }],
      [
        "tool_call",
        {
          tool: "insert_rows",
          tool_call_id: "b",
          args: { table: "exchange_rates", source_section: 1 },
        },
      ],
    ),
  );
  expect(screen.getByText("Adding rows to Exchange rates")).toBeVisible();
  expect(screen.getByText(/Step 2 of 2/)).toBeVisible();
  expect(
    within(screen.getByRole("list", { name: "Plan" })).getByText("Read the rates"),
  ).toBeVisible();
  expect(
    within(screen.getByRole("log")).getByText("Added 62 rows to Exchange rates"),
  ).toBeVisible();
  expect(screen.getByRole("group", { name: "Rows added" })).toHaveTextContent("62");
  expect(screen.getByRole("group", { name: "Already stored" })).toHaveTextContent("4");
  expect(
    screen.getByRole("img", { name: /p2 Exchange rates: 62 new, 4 already stored/ }),
  ).toBeVisible();
});

test("while it waits, it says how many changes need a decision and for how long", async () => {
  vi.mocked(getRun).mockResolvedValue({
    ...running,
    status: "awaiting_approval",
    approval_id: uuid(90),
  });
  vi.mocked(getApproval).mockResolvedValue(makeApproval());
  await open();
  expect(await screen.findByText("1 change needs your decision")).toBeVisible();
  expect(screen.getByText(/47:1\d/)).toBeVisible();
  expect(screen.getByRole("link", { name: "Review 1 change" })).toHaveAttribute(
    "href",
    `/approvals/${uuid(90)}`,
  );
});

test("cancelling says what stays", async () => {
  vi.mocked(cancelRun).mockResolvedValue({
    ...running,
    cancel_requested_at: "2026-12-18T12:31:00Z",
  });
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Cancel run" }));
  const dialog = within(screen.getByRole("dialog", { name: "Cancel this run?" }));
  expect(dialog.getByText(/Fumbo stops after the step it is on/)).toBeVisible();
  await userEvent.click(dialog.getByRole("button", { name: "Cancel run" }));
  expect(cancelRun).toHaveBeenCalledWith(id);
  expect(await screen.findByText(/Stopping after this step/)).toBeVisible();
});

test("when it ends, its summary takes the place of the live view", async () => {
  const stream = await open();
  vi.mocked(getRun).mockResolvedValue(
    makeRun({
      summary: {
        source_unchanged: false,
        tables: [],
        revisions: { applied: 0, rejected: 0, timed_out: 0 },
        declined: [],
      },
    }),
  );
  stream.end("completed");
  expect(await screen.findByText("What changed, table by table")).toBeVisible();
  expect(stream.readyState).toBe(FakeEventSource.CLOSED);
});

test("the animation can be stopped", async () => {
  await open();
  await userEvent.click(screen.getByRole("button", { name: "Pause animation" }));
  expect(screen.getByRole("button", { name: "Play animation" })).toBeVisible();
});

test("a stream that is lost for good is said", async () => {
  const stream = await open();
  stream.readyState = FakeEventSource.CLOSED;
  stream.onerror?.();
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/Reload the page/));
});
