import type { Metadata } from "next";
import { AskScreen } from "@/components/ask/AskScreen";

export const metadata: Metadata = { title: "Ask" };

export default async function ConversationPage({
  params,
}: PageProps<"/interact/[conversationId]">) {
  const { conversationId } = await params;
  return <AskScreen key={conversationId} conversationId={conversationId} />;
}
