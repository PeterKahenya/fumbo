import { expect, test } from "vitest";
import { emptyView, runView, type RunView } from "@/lib/utils/run-view";
import { makeEvents, makeRun } from "../../fixtures";

const run = makeRun();
const view = (...events: Parameters<typeof makeEvents>): RunView =>
  makeEvents(...events).reduce(runView, emptyView(run));

test("a run that has just started has its pages and nothing on them", () => {
  const { places, step, now } = view();
  expect(places.map(({ label }) => label)).toEqual(["p2", "p3", "p4–5"]);
  expect(places.every(({ found }) => Object.values(found).every((count) => count === 0))).toBe(
    true,
  );
  expect(step).toBeNull();
  expect(now).toBe("Getting ready");
});

test("a source without pages is counted by section", () => {
  const source = {
    ...run.source!,
    sections: [
      { index: 1, title: "Rows 1 to 500", pages: [] },
      { index: 2, title: "Rows 501 to 900", pages: [] },
    ],
  };
  expect(emptyView(makeRun({ source })).places.map(({ label }) => label)).toEqual(["1", "2"]);
});

test("what's found is counted where it was found, by kind", () => {
  const { places, counts } = view(
    ["values", { table: "exchange_rates", section: 1, new: 62, already_stored: 4 }],
    ["values", { table: "exchange_rates", section: 1, waiting_for_approval: 3 }],
    ["values", { table: "exchange_rates", section: 2, new: 5 }],
  );
  expect(places[0]!.found).toEqual({ added: 62, stored: 4, revised: 0, waiting: 3 });
  expect(places[1]!.found.added).toBe(5);
  expect(counts).toEqual({ added: 67, stored: 4, revised: 0, waiting: 3 });
});

test("what was approved is revised, and what was rejected waits no longer", () => {
  const before: Parameters<typeof makeEvents> = [
    ["values", { table: "exchange_rates", section: 1, waiting_for_approval: 3 }],
    ["values", { table: "exchange_rates", section: 2, waiting_for_approval: 2 }],
    ["approval", { status: "decided", operations: [] }],
  ];
  expect(view(...before).counts.waiting).toBe(0);
  expect(
    view(...before, ["values", { table: "exchange_rates", section: 1, revised: 3 }]).counts,
  ).toEqual({ added: 0, stored: 0, revised: 3, waiting: 0 });
});

test("the plan says which step it's on", () => {
  const { plan, step } = view([
    "plan",
    {
      steps: [
        { content: "Read exchange_rates", status: "completed" },
        { content: "Store the figures", status: "in_progress" },
        { content: "Finish", status: "pending" },
      ],
    },
  ]);
  expect(plan.map(({ text }) => text)).toEqual([
    "Read Exchange rates",
    "Store the figures",
    "Finish",
  ]);
  expect(step).toEqual({ number: 2, of: 3, done: 1 });
});

test("a finished plan is on its last step", () => {
  expect(view(["plan", { steps: [{ content: "Read", status: "completed" }] }]).step).toEqual({
    number: 1,
    of: 1,
    done: 1,
  });
});

test("it says what Fumbo is doing now, and where", () => {
  const reading = view([
    "tool_call",
    { tool: "read_source", tool_call_id: "a", args: { section: 3 } },
  ]);
  expect(reading.now).toBe("Reading Reserves");
  expect(reading.place).toBe(3);
  const storing = view([
    "tool_call",
    {
      tool: "insert_rows",
      tool_call_id: "b",
      args: { table: "exchange_rates", source_section: 1 },
    },
  ]);
  expect(storing.now).toBe("Adding rows to Exchange rates");
  expect(storing.place).toBe(1);
});

test("a finished run is doing nothing", () => {
  expect(view(["status", { status: "completed" }])).toMatchObject({
    now: "Finished",
    place: null,
    status: "completed",
  });
  expect(view(["status", { status: "awaiting_approval" }]).now).toBe("Waiting for a decision");
});

test("the same event twice counts once", () => {
  const [event] = makeEvents(["values", { table: "exchange_rates", section: 1, new: 5 }]);
  const once = runView(emptyView(run), event!);
  expect(runView(once, event!).counts.added).toBe(5);
});
