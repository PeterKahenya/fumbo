import type { Metadata } from "next";
import { RunScreen } from "@/components/runs/RunScreen";

export const metadata: Metadata = { title: "Run" };

export default async function RunPage({ params }: PageProps<"/runs/[id]">) {
  return <RunScreen id={(await params).id} />;
}
