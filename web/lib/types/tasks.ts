import { z } from "zod";
import { id, moment } from "./common";
import { runStatus } from "./runs";

export const taskSource = z.enum(["file", "web_page", "watched"]);
export const triggerKind = z.enum(["one_off", "recurring", "file_arrival"]);

export const taskSummary = z.object({
  id,
  name: z.string(),
  description: z.string(),
  source: taskSource,
  upload: z.object({ id, name: z.string() }).nullable(),
  source_path: z.string().nullable(),
  source_url: z.string().nullable(),
  watch_pattern: z.string().nullable(),
  trigger: triggerKind,
  cron: z.string().nullable(),
  timezone: z.string(),
  next_run_at: moment.nullable(),
  is_enabled: z.boolean(),
  latest_run: z.object({ id, number: z.number(), status: runStatus }).nullable(),
  table_count: z.number(),
});

export const taskList = z.object({ tasks: z.array(taskSummary) });

export const task = taskSummary.extend({
  special_instructions: z.string(),
  created_by: z.string().nullable(),
  created_at: moment,
  updated_at: moment,
});

export type TaskSource = z.infer<typeof taskSource>;
export type TriggerKind = z.infer<typeof triggerKind>;
export type TaskSummary = z.infer<typeof taskSummary>;
export type Task = z.infer<typeof task>;

/** A task to create. Only the fields that go with its source and trigger may be given. */
export type NewTask = {
  name: string;
  description: string;
  source: TaskSource;
  upload_id?: string;
  source_url?: string;
  watch_pattern?: string;
  trigger: TriggerKind;
  cron?: string;
  timezone?: string;
  special_instructions: string;
};
export type TaskChange = Partial<NewTask> & { is_enabled?: boolean };
