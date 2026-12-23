"use client";

import { useRouter } from "next/navigation";
import useSWR, { useSWRConfig } from "swr";
import { getConversation, getConversations, getPartData } from "@/lib/api/conversations";
import { useAssistantStore, type Question } from "@/lib/stores/assistant-store";

export const useConversations = () => useSWR("/conversations", () => getConversations());

/** A conversation with everything said in it, or nothing for as long as there is no `id`. */
export const useConversation = (id: string | null) =>
  useSWR(id && ["/conversations", id], () => getConversation(id!));

export const usePartData = (messageId: string, index: number) =>
  useSWR(["/messages/parts", messageId, index], () => getPartData(messageId, index), {
    revalidateOnFocus: false,
  });

/** Return a function that asks a question, in a new conversation if there's none yet. */
export function useAsk(conversationId: string | null): (question: Question) => Promise<void> {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const ask = useAssistantStore((store) => store.ask);
  return async (question) => {
    let id = conversationId;
    await ask(question, id, (started) => {
      if (!id) router.push(`/interact/${started}`);
      id = started;
    });
    await Promise.all([mutate("/conversations"), id && mutate(["/conversations", id])]);
  };
}
