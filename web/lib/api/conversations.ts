import {
  answerEnd,
  answerEvent,
  conversation,
  conversationList,
  conversationSummary,
  pinned,
  type AnswerEvent,
  type Conversation,
  type ConversationSummary,
  type NewQuestion,
  type Pinned,
} from "@/lib/types/conversations";
import { queryResult, type QueryResult } from "@/lib/types/widgets";
import { sseParser } from "@/lib/utils/sse";
import { ApiError, refusalOf, request } from "./client";

/** Return the user's conversations, the latest first. */
export const getConversations = async (): Promise<ConversationSummary[]> =>
  (await request(conversationList, { url: "/conversations" })).conversations;

export const startConversation = (): Promise<ConversationSummary> =>
  request(conversationSummary, { method: "post", url: "/conversations" });

export const getConversation = (id: string): Promise<Conversation> =>
  request(conversation, { url: `/conversations/${id}` });

/** Return what a chart or table of an answer shows, as the data is now. */
export const getPartData = (messageId: string, index: number): Promise<QueryResult> =>
  request(queryResult, { url: `/messages/${messageId}/parts/${index}/data` });

/** Copy a chart or table of an answer to a dashboard; without one, to the user's default. */
export const pinPart = (
  messageId: string,
  index: number,
  dashboardId: string | null,
): Promise<Pinned> =>
  request(pinned, {
    method: "post",
    url: `/messages/${messageId}/parts/${index}/pin`,
    data: dashboardId ? { dashboard_id: dashboardId } : undefined,
  });

/**
 * Ask a question, and hear the answer as it's made. It's asked with `fetch`, which can read
 * an answer in pieces.
 *
 * @param onEvent Called with each piece.
 * @param signal Stops the answer, which then rejects with an `AbortError`.
 * @throws {ApiError} When the question is refused, or the answer stops before its end.
 */
export async function askQuestion(
  conversationId: string,
  question: NewQuestion,
  onEvent: (event: AnswerEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(`/api/conversations/${conversationId}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(question),
      signal,
    });
  } catch (error) {
    throw signal?.aborted ? error : refusalOf(0);
  }
  if (!response.ok || !response.body) {
    throw refusalOf(response.status, await response.json().catch(() => undefined));
  }
  let isWhole = false;
  const feed = sseParser(({ name, data }) => {
    if (name === "end") {
      isWhole = true;
      onEvent({ type: "end", ...answerEnd.parse(JSON.parse(data)) });
    } else {
      onEvent(answerEvent.parse(JSON.parse(data)));
    }
  });
  const reader = response.body.getReader();
  const decoder = new TextDecoder(); // it keeps a letter that is split between two pieces
  try {
    for (let next = await reader.read(); !next.done; next = await reader.read()) {
      feed(decoder.decode(next.value, { stream: true }));
    }
  } catch (error) {
    if (signal?.aborted) throw error;
  }
  if (!isWhole) {
    throw new ApiError(0, "cut_off", "The answer was cut off before its end. Ask again.");
  }
}
