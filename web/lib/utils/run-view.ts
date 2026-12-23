/** What the live screen shows of a run, kept up to date one event at a time. */

import type { Run, RunEvent, RunStatus } from "@/lib/types/runs";
import { doingWords, readable } from "./run-log";

/** How many rows were found, by what became of them. */
export type Found = { added: number; stored: number; revised: number; waiting: number };

/** A part of the source: its pages, or its number when it has none. */
export type Place = { index: number; label: string; title: string; found: Found };

export type RunView = {
  status: RunStatus;
  plan: { text: string; status: "pending" | "in_progress" | "completed" }[];
  /** Which step of the plan it's on, and how many are done. */
  step: { number: number; of: number; done: number } | null;
  /** What Fumbo is doing at this moment. */
  now: string;
  /** The part of the source it's reading or storing from, by its number. */
  place: number | null;
  places: Place[];
  counts: Found;
  /** The last event counted, so none counts twice when the stream reconnects. */
  lastSeq: number;
  titles: Run["titles"];
};

const NOTHING: Found = { added: 0, stored: 0, revised: 0, waiting: 0 };

const NOW: Record<RunStatus, string> = {
  queued: "Waiting to start",
  running: "Getting ready",
  awaiting_approval: "Waiting for a decision",
  completed: "Finished",
  failed: "Stopped",
  cancelled: "Cancelled",
  rolled_back: "Rolled back",
};

function pageLabel(pages: readonly number[], index: number): string {
  if (!pages.length) return String(index);
  const [first, last] = [Math.min(...pages), Math.max(...pages)];
  return first === last ? `p${first}` : `p${first}–${last}`;
}

/** Return a run's screen before anything has happened. */
export function emptyView(run: Run): RunView {
  return {
    status: "running",
    plan: [],
    step: null,
    now: NOW.running,
    place: null,
    places: (run.source?.sections ?? []).map(({ index, title, pages }) => ({
      index,
      label: pageLabel(pages, index),
      title,
      found: NOTHING,
    })),
    counts: NOTHING,
    lastSeq: 0,
    titles: run.titles,
  };
}

const plus = (a: Found, b: Found): Found => ({
  added: a.added + b.added,
  stored: a.stored + b.stored,
  revised: a.revised + b.revised,
  waiting: a.waiting + b.waiting,
});

const count = (value: unknown): number => (typeof value === "number" ? value : 0);

/** Put a section's place in, for a source whose sections weren't known when the screen opened. */
function placesWith(places: Place[], index: number, payload: RunEvent["payload"]): Place[] {
  if (places.some((place) => place.index === index)) return places;
  const pages = Array.isArray(payload.pages) ? payload.pages.map(Number) : [];
  const title = String(payload.section_title ?? payload.title ?? `Part ${index}`);
  const place = { index, label: pageLabel(pages, index), title, found: NOTHING };
  return [...places, place].sort((a, b) => a.index - b.index);
}

function withValues(view: RunView, payload: RunEvent["payload"]): RunView {
  const found: Found = {
    added: count(payload.new),
    stored: count(payload.already_stored),
    revised: count(payload.revised) + count(payload.updated),
    waiting: count(payload.waiting_for_approval),
  };
  const index = Number(payload.section);
  return {
    ...view,
    counts: plus(view.counts, found),
    places: placesWith(view.places, index, payload).map((place) =>
      place.index === index ? { ...place, found: plus(place.found, found) } : place,
    ),
  };
}

/** Once decided, nothing waits: what was approved is counted again when it's stored. */
function withoutWaiting(view: RunView): RunView {
  const decided = (found: Found) => ({ ...found, waiting: 0 });
  return {
    ...view,
    counts: decided(view.counts),
    places: view.places.map((place) => ({ ...place, found: decided(place.found) })),
  };
}

function withPlan(view: RunView, steps: unknown): RunView {
  const plan = (Array.isArray(steps) ? steps : []).map((step: Record<string, unknown>) => ({
    text: readable(String(step.content), view.titles),
    status: step.status as RunView["plan"][number]["status"],
  }));
  const done = plan.filter(({ status }) => status === "completed").length;
  const number = Math.min(done + 1, plan.length);
  return { ...view, plan, step: plan.length ? { number, of: plan.length, done } : null };
}

function withCall(view: RunView, payload: RunEvent["payload"]): RunView {
  const args = (payload.args ?? {}) as Record<string, unknown>;
  const index = Number(args.section ?? args.source_section) || null;
  const place = view.places.find((place) => place.index === index);
  const now =
    payload.tool === "read_source" && place
      ? `Reading ${place.title}`
      : doingWords(payload, view.titles);
  return { ...view, now, place: index ?? view.place };
}

/** Take in one event of a run's log. */
export function runView(view: RunView, event: RunEvent): RunView {
  if (event.seq <= view.lastSeq) return view;
  const next = { ...view, lastSeq: event.seq };
  const { type, payload } = event;
  if (type === "values") return withValues(next, payload);
  if (type === "plan") return withPlan(next, payload.steps);
  if (type === "tool_call") return withCall(next, payload);
  if (type === "approval" && payload.status !== "pending") return withoutWaiting(next);
  if (type === "status") {
    const status = payload.status as RunStatus;
    const isGoing = status === "running";
    return { ...next, status, now: NOW[status], place: isGoing ? next.place : null };
  }
  return next;
}
