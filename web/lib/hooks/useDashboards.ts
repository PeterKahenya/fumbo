"use client";

import useSWR from "swr";
import { getDashboard, getDashboards, getWidgetData } from "@/lib/api/dashboards";
import type { TimeRange } from "@/lib/types/dashboards";

export const useDashboards = () => useSWR("/dashboards", () => getDashboards());

export const useDashboard = (id: string) => useSWR(["/dashboards", id], () => getDashboard(id));

const REFRESH_MS = 60_000; // charts follow their tables without anyone reloading

/** What a widget draws, or nothing for one that draws nothing from a query. */
export const useWidgetData = (dashboardId: string, id: string | null, range?: TimeRange) =>
  useSWR(
    id && ["/dashboards/data", dashboardId, id, range],
    () => getWidgetData(dashboardId, id!, range),
    { keepPreviousData: true, refreshInterval: REFRESH_MS },
  );
