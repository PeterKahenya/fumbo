"use client";

import useSWR from "swr";
import { getRollback } from "@/lib/api/rollbacks";
import type { Rollback } from "@/lib/types/rollbacks";

const POLL_MS = 1_000;

/** Whether the agent is working on a rollback, so that it will read differently soon. */
export const isGoing = ({ status, confirmed_at }: Rollback): boolean =>
  status === "planning" ||
  status === "running" ||
  (status === "awaiting_confirmation" && confirmed_at !== null);

/** A rollback, or nothing for as long as there is no `id`. It's followed while it's going. */
export const useRollback = (id: string | null) =>
  useSWR(id && ["/rollbacks", id], () => getRollback(id!), {
    refreshInterval: (rollback) => (rollback && !isGoing(rollback) ? 0 : POLL_MS),
  });
