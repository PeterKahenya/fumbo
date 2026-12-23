import { z } from "zod";
import { id, moment } from "./common";
import { place, type WidgetSpec } from "./widgets";

export const timeRange = z.enum(["1m", "3m", "6m", "1y", "2y", "all"]);

/** A widget. What it shows is checked when it's drawn, so that one can't take the rest down. */
export const widget = z.object({
  id,
  title: z.string(),
  spec: z.unknown(),
  layout: place,
  origin: z.enum(["ai_layout", "user", "pinned_answer"]),
});

export const dashboardSummary = z.object({
  id,
  title: z.string(),
  scope: z.enum(["personal", "shared"]),
  author: z.string(),
  table_id: id.nullable(),
  is_default: z.boolean(),
  updated_at: moment,
  widget_count: z.number(),
  pinned_count: z.number(),
});

export const dashboardList = z.object({ dashboards: z.array(dashboardSummary) });

export const dashboard = dashboardSummary.extend({
  time_range: timeRange,
  can_edit: z.boolean(),
  widgets: z.array(widget),
  hidden_widget_count: z.number(),
});

export type TimeRange = z.infer<typeof timeRange>;
export type Widget = z.infer<typeof widget>;
export type DashboardSummary = z.infer<typeof dashboardSummary>;
export type Dashboard = z.infer<typeof dashboard>;

/** Where a widget is now. */
export type PlacedWidget = Widget["layout"] & { id: string };
export type DashboardChange = Partial<{
  title: string;
  time_range: TimeRange;
  is_default: boolean;
  layout: PlacedWidget[];
}>;
export type NewWidget = { title: string; spec: WidgetSpec };
