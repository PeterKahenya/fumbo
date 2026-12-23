"use client";

import useSWR from "swr";
import { getApproval, getApprovals } from "@/lib/api/approvals";
import { usePages } from "./usePages";

const REFRESH_MS = 10_000; // another admin may decide, or time may run out

export const useApprovals = () =>
  usePages(["/approvals"], (before?: string) => getApprovals(before), {
    refreshInterval: REFRESH_MS,
  });

/** An approval, or nothing for as long as there is no `id`. */
export const useApproval = (id: string | null) =>
  useSWR(id && ["/approvals", id], () => getApproval(id!), {
    refreshInterval: (approval) => (approval && approval.status !== "pending" ? 0 : REFRESH_MS),
  });

/** Several approvals that are closed, in this order. */
export const useDecisions = (ids: readonly string[]) =>
  useSWR(ids.length ? ["/approvals/closed", ...ids] : null, () =>
    Promise.all(ids.map((id) => getApproval(id))),
  );
