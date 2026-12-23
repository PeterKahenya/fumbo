import type { Metadata } from "next";
import { AskScreen } from "@/components/ask/AskScreen";

export const metadata: Metadata = { title: "Ask" };

export default async function AskPage({ searchParams }: PageProps<"/interact">) {
  const { table } = await searchParams;
  return <AskScreen tableId={typeof table === "string" ? table : undefined} />;
}
