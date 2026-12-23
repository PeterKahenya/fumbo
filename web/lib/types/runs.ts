import { z } from "zod";
import { id, moment } from "./common";

export const runStatus = z.enum([
  "queued",
  "running",
  "awaiting_approval",
  "completed",
  "failed",
  "rolled_back",
  "cancelled",
]);
export const runTrigger = z.enum(["one_off", "recurring", "file_arrival", "rerun"]);

/** What people call a run: its task's name and its number. */
export const runName = z.object({
  id,
  task: z.object({ id, name: z.string(), is_deleted: z.boolean() }),
  number: z.number(),
});

export const runSummary = runName.extend({
  trigger: runTrigger,
  status: runStatus,
  queued_at: moment,
  started_at: moment.nullable(),
  finished_at: moment.nullable(),
  cancel_requested_at: moment.nullable(),
  error: z.string().nullable(),
  is_partly_rolled_back: z.boolean(),
});

export const listedRun = runSummary.extend({
  changes: z.object({
    inserted: z.number(),
    updated: z.number(),
    deleted: z.number(),
    already_stored: z.number(),
    structure: z.number(),
  }),
});

export const runList = z.object({
  runs: z.array(listedRun),
  counts: z.partialRecord(runStatus, z.number()),
  next: id.nullable(),
});

export const section = z.object({
  index: z.number(),
  title: z.string(),
  pages: z.array(z.number()).default([]),
});

export const tableTitles = z.object({
  title: z.string(),
  columns: z.record(z.string(), z.string()),
});

/** What a run left behind, table by table. */
export const runReport = z.object({
  source_unchanged: z.boolean(),
  tables: z.array(
    z.object({
      table_id: id,
      title: z.string().nullable(),
      change: z.enum(["created", "changed", "removed"]).nullable(),
      columns: z.array(z.object({ title: z.string(), change: z.string() })),
      inserted: z.number(),
      updated: z.number(),
      deleted: z.number(),
      already_stored: z.number(),
    }),
  ),
  revisions: z.object({ applied: z.number(), rejected: z.number(), timed_out: z.number() }),
  declined: z.array(
    z.object({
      operation_id: id,
      kind: z.string(),
      status: z.string(),
      table: z.string().nullable(),
      feedback: z.string().nullable(),
    }),
  ),
});

export const rollbackStatus = z.enum([
  "planning",
  "awaiting_confirmation",
  "cancelled",
  "running",
  "completed",
  "failed",
]);

export const run = runSummary.extend({
  triggered_by: z.string().nullable(),
  cancelled_by: z.string().nullable(),
  rerun_of: z.object({ id, number: z.number() }).nullable(),
  approval_id: id.nullable(),
  rollback: z.object({ id, status: rollbackStatus }).nullable(),
  trigger_file: z.string().nullable(),
  source: z
    .object({
      id,
      kind: z.enum(["file", "web_page"]),
      origin_uri: z.string(),
      mime_type: z.string().nullable(),
      size_bytes: z.number(),
      sections: z.array(section),
      retrieved_at: moment,
    })
    .nullable(),
  summary: runReport.nullable(),
  titles: z.record(z.string(), tableTitles),
});

export const runEvent = z.object({
  seq: z.number(),
  type: z.enum([
    "status",
    "message",
    "tool_call",
    "tool_result",
    "plan",
    "values",
    "approval",
    "error",
    "summary",
    "rollback",
  ]),
  payload: z.record(z.string(), z.unknown()),
  created_at: moment,
});

export const runEventList = z.object({ events: z.array(runEvent), next: z.number().nullable() });

export type RunStatus = z.infer<typeof runStatus>;
export type RunTrigger = z.infer<typeof runTrigger>;
export type RunName = z.infer<typeof runName>;
export type RunSummary = z.infer<typeof runSummary>;
export type ListedRun = z.infer<typeof listedRun>;
export type RunList = z.infer<typeof runList>;
export type Run = z.infer<typeof run>;
export type RunEvent = z.infer<typeof runEvent>;
export type RunReport = z.infer<typeof runReport>;
export type Titles = Run["titles"];
