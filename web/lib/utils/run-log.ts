/** A run's log as sentences. The log holds what the agent wrote, stored names and all. */

import type { RunEvent, Titles } from "@/lib/types/runs";
import { countOf } from "./format";

/** What kind of line it is: reading, done, retrying, waiting, added, skipped, revised, deleted. */
export type Mark = "›" | "✓" | "!" | "⏸" | "+" | "–" | "±" | "−" | "↺";

export type LogLine = {
  /** Tells lines apart: one event can make several. */
  key: string;
  at: string;
  mark: Mark;
  text: string;
};

type Payload = Record<string, unknown>;
type Call = { tool: string; args: Payload };

const QUOTED_RE = /`([^`]+)`/g;
const STORED_NAME_RE = /\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b/g;
const PATH_RE = /^\/properties\/([^/]+)(?:\/items\/properties\/([^/]+))?/;

const asObject = (value: unknown): Payload =>
  typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Payload) : {};
const asList = (value: unknown): Payload[] => (Array.isArray(value) ? value.map(asObject) : []);
const asCount = (value: unknown): number => (typeof value === "number" ? value : 0);

/** Name a table as people know it. One that has no name yet is "a table". */
function tableName(name: unknown, titles: Titles): string {
  return titles[String(name)]?.title ?? "a table";
}

function columnTitle(name: string, titles: Titles): string | undefined {
  return Object.values(titles).find(({ columns }) => name in columns)?.columns[name];
}

/** Replace stored names in what the agent wrote with the names people know. */
export function readable(text: string, titles: Titles): string {
  const name = (stored: string) =>
    titles[stored]?.title ?? columnTitle(stored, titles) ?? stored.replaceAll("_", " ");
  return text
    .replace(QUOTED_RE, (_, quoted: string) => name(quoted))
    .replace(STORED_NAME_RE, name)
    .replaceAll("**", "");
}

/** Read which table and column a tool call is about, as people know them. */
function subjectOf(args: Payload, titles: Titles): { table: string; column: string } {
  const operation = asObject(args.operation);
  const [, stored, storedColumn] = PATH_RE.exec(String(operation.from ?? operation.path)) ?? [];
  const given = asObject(operation.value).title;
  const title = typeof given === "string" ? given : undefined;
  const table = titles[String(args.table ?? stored)]?.title;
  return {
    table: table ?? (storedColumn ? undefined : title) ?? "a table",
    column: title ?? columnTitle(storedColumn ?? "", titles) ?? "a column",
  };
}

type Words = (names: { table: string; column: string }) => string;

/** For each tool: what it's doing, what went wrong, and what it did if no other event says. */
const TOOLS: Partial<Record<string, { doing: Words; failed: Words; done?: [Mark, Words] }>> = {
  read_source: { doing: () => "Reading the source", failed: () => "read part of the source" },
  describe_table: {
    doing: ({ table }) => `Looking at ${table}`,
    failed: ({ table }) => `look at ${table}`,
    done: ["›", ({ table }) => `Looked at ${table}`],
  },
  search_rows: {
    doing: ({ table }) => `Looking up rows in ${table}`,
    failed: ({ table }) => `look up rows in ${table}`,
    done: ["›", ({ table }) => `Looked up rows in ${table}`],
  },
  query_data: {
    doing: () => "Checking stored figures",
    failed: () => "check stored figures",
    done: ["›", () => "Checked stored figures"],
  },
  create_table: {
    doing: ({ table }) => `Creating a table: ${table}`,
    failed: ({ table }) => `create a table: ${table}`,
    done: ["+", ({ table }) => `Created a table: ${table}`],
  },
  change_table: {
    doing: ({ table }) => `Changing the wording of ${table}`,
    failed: ({ table }) => `change the wording of ${table}`,
    done: ["✓", ({ table }) => `Changed the wording of ${table}`],
  },
  remove_table: {
    doing: ({ table }) => `Removing a table: ${table}`,
    failed: ({ table }) => `remove a table: ${table}`,
    done: ["−", ({ table }) => `Removed a table: ${table}`],
  },
  add_column: {
    doing: ({ table }) => `Adding a column to ${table}`,
    failed: ({ table }) => `add a column to ${table}`,
    done: ["+", ({ table, column }) => `Added a column, ${column}, to ${table}`],
  },
  change_column: {
    doing: ({ table }) => `Changing a column of ${table}`,
    failed: ({ table }) => `change a column of ${table}`,
    done: ["✓", ({ table, column }) => `Changed a column, ${column}, of ${table}`],
  },
  remove_column: {
    doing: ({ table }) => `Removing a column from ${table}`,
    failed: ({ table }) => `remove a column from ${table}`,
    done: ["−", ({ table, column }) => `Removed a column, ${column}, from ${table}`],
  },
  // What these stored is told by the events that count it.
  insert_row: {
    doing: ({ table }) => `Adding rows to ${table}`,
    failed: ({ table }) => `add rows to ${table}`,
  },
  insert_rows: {
    doing: ({ table }) => `Adding rows to ${table}`,
    failed: ({ table }) => `add rows to ${table}`,
  },
  update_rows: {
    doing: ({ table }) => `Changing rows of ${table}`,
    failed: ({ table }) => `change rows of ${table}`,
  },
  delete_rows: {
    doing: ({ table }) => `Deleting rows from ${table}`,
    failed: ({ table }) => `delete rows from ${table}`,
  },
};

/** Say what a tool call is doing, for as long as it's under way. */
export function doingWords(call: Payload, titles: Titles): string {
  const words = TOOLS[String(call.tool)];
  return words ? words.doing(subjectOf(asObject(call.args), titles)) : "Working";
}

/** Write a section's pages: ", page 2" or ", pages 4–5", or nothing if it has none. */
export function pagesInWords(pages: unknown): string {
  const all = Array.isArray(pages) ? pages.map(Number) : [];
  if (!all.length) return "";
  const [first, last] = [Math.min(...all), Math.max(...all)];
  return first === last ? `, page ${first}` : `, pages ${first}–${last}`;
}

type Line = [Mark, string];

function valueLines(payload: Payload, titles: Titles): Line[] {
  const table = tableName(payload.table, titles);
  const rows = (name: string) => countOf(asCount(payload[name]), "row");
  const lines: [string, Mark, (rows: string, count: number) => string][] = [
    ["new", "+", (rows) => `Added ${rows} to ${table}`],
    [
      "already_stored",
      "–",
      (rows, count) =>
        `${rows} ${count === 1 ? "is" : "are"} already stored in ${table}, so ${count === 1 ? "it was" : "they were"} skipped`,
    ],
    [
      "revision_candidates",
      "±",
      (rows, count) =>
        `${rows} in ${table} ${count === 1 ? "differs" : "differ"} from what is stored`,
    ],
    ["waiting_for_approval", "⏸", (rows) => `${rows} of ${table} would change`],
    ["revised", "±", (rows) => `Corrected ${rows} in ${table}`],
    ["updated", "±", (rows) => `Changed ${rows} in ${table}`],
    ["deleted", "−", (rows) => `Deleted ${rows} from ${table}`],
  ];
  return lines
    .filter(([name]) => asCount(payload[name]) > 0)
    .map(([name, mark, words]) => [mark, words(rows(name), asCount(payload[name]))]);
}

function approvalLines({ status, operations }: Payload): Line[] {
  const asked = asList(operations);
  const changes = countOf(asked.length, "change");
  if (status === "pending") return [["⏸", `Asked an admin about ${changes}`]];
  if (status === "timed_out") {
    const count = asked.length === 1 ? "counts" : "count";
    return [["⏸", `Nobody decided in time, so ${changes} ${count} as rejected`]];
  }
  if (status !== "decided") return []; // cancelled with its run, which says so itself
  const rejected = asked.filter((operation) => operation.status === "rejected").length;
  const approved = asked.length - rejected;
  const words = [approved && `${approved} approved`, rejected && `${rejected} rejected`];
  return [["✓", `Decided: ${words.filter(Boolean).join(", ")}`]];
}

function rollbackLines({ status, plan, reason }: Payload): Line[] {
  if (status === "running") return [["↺", "Rolling back"]];
  if (status === "failed") return [["!", `The rollback failed. ${String(reason ?? "")}`.trim()]];
  const isPartial = status === "completed" && asList(asObject(plan).blocked).length > 0;
  return isPartial
    ? [["↺", "Partly rolled back: some changes stay because later runs need them"]]
    : []; // one that undid everything gives the run a new status, which says so
}

// A change that was turned down comes back as an error too, but the decision says it already.
const DECIDED_RE = /^(An admin rejected|No admin decided)/;

function resultLines(payload: Payload, call: Call | undefined, titles: Titles): Line[] {
  const tool = String(payload.tool ?? call?.tool);
  const words = TOOLS[tool];
  if (!words) return [];
  const subject = subjectOf(call?.args ?? {}, titles);
  if (payload.status === "error") {
    if (DECIDED_RE.test(String(payload.output))) return [];
    return [["!", `Couldn't ${words.failed(subject)}. Fumbo looks at why and tries again`]];
  }
  if (tool === "read_source") {
    const title = readable(String(payload.title ?? "part of the source"), titles);
    return [["›", `Read ${title}${pagesInWords(payload.pages)}`]];
  }
  return words.done ? [[words.done[0], words.done[1](subject)]] : [];
}

/** Write a run's log, a sentence for everything worth knowing. */
export function logLines(events: readonly RunEvent[], titles: Titles): LogLine[] {
  const calls = new Map<unknown, Call>();
  let hasStarted = false;
  let hasPlan = false;

  function statusLines({ status, reason }: Payload): Line[] {
    if (status === "running") {
      const words = hasStarted ? "Carrying on" : "Run started";
      hasStarted = true;
      return [["›", words]];
    }
    const why = typeof reason === "string" && reason ? `. ${reason}` : "";
    if (status === "completed") return [["✓", "Run completed"]];
    if (status === "failed") return [["!", `Run failed${why}`]];
    if (status === "cancelled") return [["–", "Run cancelled"]];
    if (status === "rolled_back") return [["↺", "Run rolled back"]];
    return []; // what it waits for has a line of its own
  }

  function linesOf({ type, payload }: RunEvent): Line[] {
    switch (type) {
      case "status":
        return statusLines(payload);
      case "plan": {
        if (hasPlan) return []; // later ones only tick steps off
        hasPlan = true;
        return [["✓", `Made a plan with ${countOf(asList(payload.steps).length, "step")}`]];
      }
      case "message":
        return [["›", readable(String(payload.text), titles)]];
      case "tool_call":
        calls.set(payload.tool_call_id, {
          tool: String(payload.tool),
          args: asObject(payload.args),
        });
        return [];
      case "tool_result":
        return resultLines(payload, calls.get(payload.tool_call_id), titles);
      case "values":
        return valueLines(payload, titles);
      case "approval":
        return approvalLines(payload);
      case "rollback":
        return rollbackLines(payload);
      default:
        return [];
    }
  }

  return events.flatMap((event) =>
    linesOf(event).map(([mark, text], index) => ({
      key: `${event.seq}.${index}`,
      at: event.created_at,
      mark,
      text,
    })),
  );
}
