import { z } from "zod";
import { id, moment } from "./common";
import { runName, section } from "./runs";

export const operationKind = z.enum([
  "create_table",
  "change_table",
  "remove_table",
  "add_column",
  "change_column",
  "remove_column",
  "insert_row",
  "insert_rows",
  "update_rows",
  "delete_rows",
]);
export const operationStatus = z.enum([
  "proposed",
  "approved",
  "rejected",
  "timed_out",
  "cancelled",
  "applied",
  "failed",
]);

export const changeSummary = z.object({
  id,
  kind: operationKind,
  status: operationStatus,
  table_title: z.string(),
  column_title: z.string().nullable(),
  count: z.number().nullable(),
  is_revision: z.boolean(),
  decided_by: z.string().nullable(),
  decided_at: moment.nullable(),
  feedback: z.string().nullable(),
});

export const approvalSummary = z.object({
  id,
  run: runName,
  status: z.enum(["pending", "decided", "timed_out", "cancelled"]),
  requested_at: moment,
  expires_at: moment,
  resolved_at: moment.nullable(),
  seconds_left: z.number().nullable(),
  changes: z.array(changeSummary),
});

export const approvalList = z.object({
  approvals: z.array(approvalSummary),
  next: id.nullable(),
});

const previewColumn = z.object({
  title: z.string(),
  description: z.string(),
  type: z.string(),
  format: z.string().nullable(),
  sql_type: z.string().nullable(),
  is_key: z.boolean(),
  is_required: z.boolean(),
  refers_to: z.string().nullable(),
});
const previewValue = z.object({ title: z.string(), value: z.unknown() });
const previewRow = z.object({
  row_id: z.number(),
  key: z.array(previewValue),
  before: z.array(previewValue),
  after: z.array(previewValue),
});

export const preview = z.object({
  table_title: z.string(),
  reason: z.string(),
  section,
  description: z.string().nullable(),
  columns: z.array(previewColumn).nullable(),
  column_title: z.string().nullable(),
  before: previewColumn.nullable(),
  after: previewColumn.nullable(),
  row_count: z.number().nullable(),
  unconvertible: z.number().nullable(),
  altered: z.number().nullable(),
  archived_values: z.number().nullable(),
  is_revision: z.boolean().nullable(),
  filters: z.array(previewValue.extend({ op: z.string() })).nullable(),
  values: z.array(previewValue).nullable(),
  count: z.number().nullable(),
  sample: z.array(previewRow).nullable(),
});

export const operation = z.object({
  id,
  kind: operationKind,
  status: operationStatus,
  preview,
  excerpt: z.object({ text: z.string(), is_cut_short: z.boolean() }).nullable(),
  decided_by: z.string().nullable(),
  decided_at: moment.nullable(),
  feedback: z.string().nullable(),
  error: z.string().nullable(),
});

export const approval = approvalSummary.extend({ operations: z.array(operation) });

export type OperationKind = z.infer<typeof operationKind>;
export type OperationStatus = z.infer<typeof operationStatus>;
export type ChangeSummary = z.infer<typeof changeSummary>;
export type ApprovalSummary = z.infer<typeof approvalSummary>;
export type ApprovalList = z.infer<typeof approvalList>;
export type PreviewColumn = z.infer<typeof previewColumn>;
export type PreviewValue = z.infer<typeof previewValue>;
export type PreviewRow = z.infer<typeof previewRow>;
export type Preview = z.infer<typeof preview>;
export type Operation = z.infer<typeof operation>;
export type Approval = z.infer<typeof approval>;

export type Decision =
  { decision: "approve" | "reject" } | { decision: "feedback"; message: string };
