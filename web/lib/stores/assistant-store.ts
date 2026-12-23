import { create } from "zustand";
import { ApiError } from "@/lib/api/client";
import { askQuestion, startConversation } from "@/lib/api/conversations";
import type { TableRef } from "@/lib/types/catalogue";
import type { AnswerEvent } from "@/lib/types/conversations";

/** A question, with the tables it names. */
export type Question = { text: string; tables: readonly TableRef[] };

export const NO_DRAFT: Question = { text: "", tables: [] };

/** A question that was just asked, and as much of its answer as there is. */
export type LiveAnswer = {
  /** Empty until a new conversation has been started. */
  conversationId: string | null;
  question: string;
  /** The answer's words so far. Its finished parts replace them. */
  words: string;
  /** What Fumbo has looked at so far. */
  trace: string[];
  /** The answer once it's finished and saved. */
  answer: { id: string; parts: unknown[] } | null;
};

type AssistantStore = {
  /** What is in the question box. */
  draft: Question;
  live: LiveAnswer | null;
  /** Why the last question has no answer. */
  problem: ApiError | null;
  setDraft: (draft: Question) => void;
  /**
   * Ask a question, unless one is still being answered. It's done when the answer is.
   *
   * @param conversationId Where to ask it; null starts a conversation.
   * @param onStart Called with the conversation once the question is on its way.
   */
  ask: (
    question: Question,
    conversationId: string | null,
    onStart?: (conversationId: string) => void,
  ) => Promise<void>;
  /** Give up the answer that is being made. */
  stop: () => void;
};

let stopping = new AbortController();

export const useAssistantStore = create<AssistantStore>()((set, get) => {
  const change = (how: (live: LiveAnswer) => Partial<LiveAnswer>) =>
    set(({ live }) => (live ? { live: { ...live, ...how(live) } } : {}));

  return {
    draft: NO_DRAFT,
    live: null,
    problem: null,
    setDraft: (draft) => set({ draft }),
    stop: () => stopping.abort(),
    ask: async (question, conversationId, onStart) => {
      if (isAnswering(get().live)) return;
      stopping = new AbortController();
      const { signal } = stopping;
      const parts: unknown[] = []; // kept until the end: charts are read from a saved answer
      set({
        draft: NO_DRAFT,
        problem: null,
        live: { conversationId, question: question.text, words: "", trace: [], answer: null },
      });
      function hear(event: AnswerEvent): void {
        if (event.type === "token") change(({ words }) => ({ words: words + event.text }));
        if (event.type === "trace") change(({ trace }) => ({ trace: [...trace, event.text] }));
        if (event.type === "part") parts.push(event.part);
        if (event.type === "end") change(() => ({ answer: { id: event.message_id, parts } }));
      }
      try {
        const id = conversationId ?? (await startConversation()).id;
        if (signal.aborted) {
          if (!get().draft.text) set({ draft: question }); // it was never sent
          return;
        }
        change(() => ({ conversationId: id }));
        onStart?.(id);
        const table_ids = question.tables.map((table) => table.id);
        await askQuestion(id, { text: question.text, table_ids }, hear, signal);
      } catch (error) {
        if (!signal.aborted) {
          if (!(error instanceof ApiError)) throw error;
          // One that was cut off is in its conversation already.
          const isKept = error.code === "cut_off" || get().draft.text;
          set({ problem: error, ...(isKept ? {} : { draft: question }) });
        }
      } finally {
        if (!get().live?.answer) set({ live: null });
      }
    },
  };
});

/** Whether an answer is still being made. */
export const isAnswering = (live: LiveAnswer | null): boolean => live !== null && !live.answer;
