import type { Metadata } from "next";
import { ApprovalScreen } from "@/components/approvals/ApprovalScreen";

export const metadata: Metadata = { title: "Approval" };

export default async function ApprovalPage({ params }: PageProps<"/approvals/[id]">) {
  return <ApprovalScreen id={(await params).id} />;
}
