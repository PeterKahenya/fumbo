import { z } from "zod";
import { operationKind } from "./approvals";
import { id, moment } from "./common";
import { rollbackStatus, runName } from "./runs";

const planned = z.object({
  change: operationKind,
  table: z.string(),
  column: z.string().nullable(),
  count: z.number(),
});

export const rollbackPlan = z.object({
  complete: z.boolean(),
  reverts: z.array(planned),
  blocked: z.array(planned.extend({ run_id: id, run: z.string(), reason: z.string() })),
  warnings: z.array(
    z.object({ run_id: id, run: z.string(), table: z.string(), already_stored: z.number() }),
  ),
});

export const rollback = z.object({
  id,
  run: runName,
  status: rollbackStatus,
  plan: rollbackPlan.nullable(),
  plan_digest: z.string().nullable(),
  requested_by: z.string().nullable(),
  requested_at: moment,
  confirmed_by: z.string().nullable(),
  confirmed_at: moment.nullable(),
  started_at: moment.nullable(),
  finished_at: moment.nullable(),
  error: z.string().nullable(),
});

export type PlannedChange = z.infer<typeof planned>;
export type RollbackPlan = z.infer<typeof rollbackPlan>;
export type Rollback = z.infer<typeof rollback>;
