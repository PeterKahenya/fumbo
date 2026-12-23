import { z } from "zod";
import { tableRef, tableSummary } from "./catalogue";
import { moment } from "./common";
import { dashboard, dashboardSummary } from "./dashboards";
import { runName, runSummary } from "./runs";
import { taskSummary } from "./tasks";

/** A table that changed lately. */
export const recentTable = tableSummary.extend({
  /** How many rows the latest run that wrote to it changed. */
  last_change: z
    .object({ inserted: z.number(), updated: z.number(), deleted: z.number() })
    .nullable(),
});

/** Something that happened to a run. */
export const activity = z.object({
  kind: z.enum(["started", "waiting", "completed", "failed", "cancelled", "rolled_back"]),
  run: runName,
  at: moment,
  /** Why a run failed. */
  detail: z.string().nullable(),
});

export const home = z.object({
  /** The one the settings choose, if there is one. */
  dashboard: dashboard.nullable(),
  recent_tables: z.array(recentTable),
  dashboards: z.array(dashboardSummary),
  /** Explorers aren't told about any of this. */
  admin: z
    .object({
      active_runs: z.array(
        z.object({
          run: runSummary,
          /** Its own plan, once it has one. */
          progress: z
            .object({ done: z.number(), total: z.number(), current: z.string().nullable() })
            .nullable(),
        }),
      ),
      approvals: z.object({ count: z.number(), soonest_expires_at: moment.nullable() }),
      unhandled_files: z.object({ count: z.number(), latest_name: z.string().nullable() }),
      activity: z.array(activity),
    })
    .optional(),
});

/** What search found, by kind. Explorers find tables and dashboards only. */
export const found = z.object({
  tables: z.array(tableRef.extend({ description: z.string() })),
  dashboards: z.array(dashboardSummary),
  tasks: z.array(taskSummary).optional(),
  runs: z.array(runSummary).optional(),
});

export type RecentTable = z.infer<typeof recentTable>;
export type Activity = z.infer<typeof activity>;
export type Home = z.infer<typeof home>;
export type Found = z.infer<typeof found>;
