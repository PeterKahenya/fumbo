import type { Metadata } from "next";
import { DashboardsScreen } from "@/components/dashboards/DashboardsScreen";

export const metadata: Metadata = { title: "Dashboards" };

export default function DashboardsPage() {
  return <DashboardsScreen />;
}
