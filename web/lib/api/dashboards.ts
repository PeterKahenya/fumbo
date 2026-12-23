import {
  dashboard,
  dashboardList,
  widget,
  type Dashboard,
  type DashboardChange,
  type DashboardSummary,
  type NewWidget,
  type TimeRange,
  type Widget,
} from "@/lib/types/dashboards";
import { queryResult, type QueryResult } from "@/lib/types/widgets";
import { request, send } from "./client";

/** Return the user's own dashboards, then those shared with everyone. */
export const getDashboards = async (): Promise<DashboardSummary[]> =>
  (await request(dashboardList, { url: "/dashboards" })).dashboards;

export const createDashboard = (title: string): Promise<Dashboard> =>
  request(dashboard, { method: "post", url: "/dashboards", data: { title } });

export const getDashboard = (id: string): Promise<Dashboard> =>
  request(dashboard, { url: `/dashboards/${id}` });

export const changeDashboard = (id: string, change: DashboardChange): Promise<Dashboard> =>
  request(dashboard, { method: "patch", url: `/dashboards/${id}`, data: change });

export const deleteDashboard = (id: string): Promise<void> =>
  send({ method: "delete", url: `/dashboards/${id}` });

/** Share a dashboard with everyone. */
export const publishDashboard = (id: string): Promise<Dashboard> =>
  request(dashboard, { method: "post", url: `/dashboards/${id}/publish` });

/** Make a shared dashboard its author's own again. */
export const unpublishDashboard = (id: string): Promise<void> =>
  send({ method: "post", url: `/dashboards/${id}/unpublish` });

/** Put a widget on a dashboard, where the service finds room for it. */
export const addWidget = (dashboardId: string, added: NewWidget): Promise<Widget> =>
  request(widget, { method: "post", url: `/dashboards/${dashboardId}/widgets`, data: added });

export const removeWidget = (dashboardId: string, id: string): Promise<void> =>
  send({ method: "delete", url: `/dashboards/${dashboardId}/widgets/${id}` });

/** Return what a widget draws, for the dashboard's time range or another one. */
export const getWidgetData = (
  dashboardId: string,
  id: string,
  timeRange?: TimeRange,
): Promise<QueryResult> =>
  request(queryResult, {
    url: `/dashboards/${dashboardId}/widgets/${id}/data`,
    params: { time_range: timeRange },
  });
