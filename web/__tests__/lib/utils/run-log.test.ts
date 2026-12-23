import { expect, test } from "vitest";
import { logLines } from "@/lib/utils/run-log";
import { makeEvents, makeRun } from "../../fixtures";

const { titles } = makeRun();
const words = (...events: Parameters<typeof makeEvents>) =>
  logLines(makeEvents(...events), titles).map(({ mark, text }) => `${mark} ${text}`);

test("rows that were stored, skipped or need a decision each get a line", () => {
  expect(
    words([
      "values",
      { table: "exchange_rates", section: 1, new: 62, already_stored: 4, revision_candidates: 1 },
    ]),
  ).toEqual([
    "+ Added 62 rows to Exchange rates",
    "– 4 rows are already stored in Exchange rates, so they were skipped",
    "± 1 row in Exchange rates differs from what is stored",
  ]);
});

test("changes that were approved say what they did", () => {
  expect(
    words(
      ["values", { table: "exchange_rates", section: 1, waiting_for_approval: 4 }],
      ["values", { table: "exchange_rates", section: 1, revised: 4 }],
      ["values", { table: "exchange_rates", section: 1, deleted: 2 }],
    ),
  ).toEqual([
    "⏸ 4 rows of Exchange rates would change",
    "± Corrected 4 rows in Exchange rates",
    "− Deleted 2 rows from Exchange rates",
  ]);
});

test("reading a section says which", () => {
  expect(
    words(
      ["tool_call", { tool: "read_source", tool_call_id: "a", args: { section: 2 } }],
      [
        "tool_result",
        {
          tool: "read_source",
          tool_call_id: "a",
          status: "success",
          title: "Reserves",
          pages: [4, 5],
        },
      ],
    ),
  ).toEqual(["› Read Reserves, pages 4–5"]);
});

test("a change to a table's structure is told when it's done", () => {
  expect(
    words(
      [
        "tool_call",
        {
          tool: "add_column",
          tool_call_id: "a",
          args: {
            operation: {
              op: "add",
              path: "/properties/exchange_rates/items/properties/volume",
              value: { title: "Volume traded" },
            },
          },
        },
      ],
      ["tool_result", { tool: "add_column", tool_call_id: "a", status: "success", output: "{}" }],
    ),
  ).toEqual(["+ Added a column, Volume traded, to Exchange rates"]);
});

test("what didn't work is said without its insides", () => {
  expect(
    words(
      ["tool_call", { tool: "insert_rows", tool_call_id: "a", args: { table: "exchange_rates" } }],
      [
        "tool_result",
        {
          tool: "insert_rows",
          tool_call_id: "a",
          status: "error",
          output: 'null value in column "kes_per_unit"',
        },
      ],
    ),
  ).toEqual(["! Couldn't add rows to Exchange rates. Fumbo looks at why and tries again"]);
});

test("the states of a run and its approvals", () => {
  expect(
    words(
      ["status", { status: "running" }],
      [
        "plan",
        {
          steps: [
            { content: "Read", status: "pending" },
            { content: "Store", status: "pending" },
          ],
        },
      ],
      [
        "plan",
        {
          steps: [
            { content: "Read", status: "completed" },
            { content: "Store", status: "pending" },
          ],
        },
      ],
      ["approval", { status: "pending", operations: [{ id: "1" }, { id: "2" }] }],
      ["status", { status: "awaiting_approval" }],
      [
        "approval",
        {
          status: "decided",
          operations: [
            { id: "1", status: "approved" },
            { id: "2", status: "rejected" },
          ],
        },
      ],
      ["status", { status: "running" }],
      ["summary", {}],
      ["status", { status: "completed" }],
    ),
  ).toEqual([
    "› Run started",
    "✓ Made a plan with 2 steps",
    "⏸ Asked an admin about 2 changes",
    "✓ Decided: 1 approved, 1 rejected",
    "› Carrying on",
    "✓ Run completed",
  ]);
});

test("an approval that ran out, a failure and a cancelled run", () => {
  expect(
    words(
      ["approval", { status: "timed_out", operations: [{ id: "1", status: "timed_out" }] }],
      ["status", { status: "failed", reason: "The source page could not be reached." }],
      ["status", { status: "cancelled" }],
    ),
  ).toEqual([
    "⏸ Nobody decided in time, so 1 change counts as rejected",
    "! Run failed. The source page could not be reached.",
    "– Run cancelled",
  ]);
});

test("rollbacks are part of the log", () => {
  expect(
    words(
      ["rollback", { status: "running" }],
      ["rollback", { status: "completed", plan: { blocked: [{}], reverts: [] } }],
      ["status", { status: "rolled_back" }],
      ["rollback", { status: "failed", reason: "The data changed meanwhile." }],
    ),
  ).toEqual([
    "↺ Rolling back",
    "↺ Partly rolled back: some changes stay because later runs need them",
    "↺ Run rolled back",
    "! The rollback failed. The data changed meanwhile.",
  ]);
});

test("Fumbo's own words are shown without stored names", () => {
  expect(
    words(["message", { text: "The rates belong in `exchange_rates` (kes_per_unit)." }]),
  ).toEqual(["› The rates belong in Exchange rates (KES per unit)."]);
});

test("a table nobody has named yet isn't shown by its stored name", () => {
  expect(words(["values", { table: "fx_reserves_v2", section: 1, new: 1 }])).toEqual([
    "+ Added 1 row to a table",
  ]);
});
