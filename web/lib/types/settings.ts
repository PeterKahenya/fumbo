import { z } from "zod";
import { id, moment } from "./common";

export const visibility = z.enum(["all", "granted"]);

export const settings = z.object({
  is_setup_complete: z.boolean(),
  setup_completed_at: moment.nullable(),
  self_signup_enabled: z.boolean(),
  watch_interval_seconds: z.number(),
  approval_timeout_minutes: z.number(),
  email_on_approval_needed: z.boolean(),
  email_on_run_failed: z.boolean(),
  email_on_approval_timeout: z.boolean(),
  email_on_unhandled_file: z.boolean(),
  new_table_visibility: visibility,
  home_dashboard_id: id.nullable(),
  updated_by: z.string().nullable(),
  updated_at: moment,
});

export type Visibility = z.infer<typeof visibility>;
export type Settings = z.infer<typeof settings>;
export type SettingsChange = Partial<
  Omit<Settings, "is_setup_complete" | "setup_completed_at" | "updated_by" | "updated_at">
>;
