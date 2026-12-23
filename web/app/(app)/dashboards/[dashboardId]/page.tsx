import type { Metadata } from "next";
import { DashboardScreen } from "@/components/dashboards/DashboardScreen";

export const metadata: Metadata = { title: "Dashboard" };

export default async function DashboardPage({ params }: PageProps<"/dashboards/[dashboardId]">) {
  const { dashboardId } = await params;
  return <DashboardScreen key={dashboardId} id={dashboardId} />;
}
