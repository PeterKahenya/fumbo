import { rollback, type Rollback } from "@/lib/types/rollbacks";
import { request } from "./client";

/** Work out what rolling a run back would do. Nothing changes until it's confirmed. */
export const planRollback = (runId: string): Promise<Rollback> =>
  request(rollback, { method: "post", url: `/runs/${runId}/rollbacks` });

export const getRollback = (id: string): Promise<Rollback> =>
  request(rollback, { url: `/rollbacks/${id}` });

/** Carry out a plan. The digest says which plan the person saw. */
export const confirmRollback = (id: string, planDigest: string): Promise<Rollback> =>
  request(rollback, {
    method: "post",
    url: `/rollbacks/${id}/confirm`,
    data: { plan_digest: planDigest },
  });

export const cancelRollback = (id: string): Promise<Rollback> =>
  request(rollback, { method: "post", url: `/rollbacks/${id}/cancel` });
