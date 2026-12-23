import { beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { askQuestion, startConversation } from "@/lib/api/conversations";
import { NO_DRAFT, useAssistantStore } from "@/lib/stores/assistant-store";
import type { AnswerEvent } from "@/lib/types/conversations";
import { answerParts, makeConversation, uuid } from "../../fixtures";

vi.mock("@/lib/api/conversations");

const C = uuid(500);
const rates = { id: uuid(200), title: "Exchange rates" };
const question = { text: "How is @Exchange rates?", tables: [rates] };
const store = () => useAssistantStore.getState();

let say: (event: AnswerEvent) => void;
let finish: () => void;
let fail: (error: Error) => void;
let signal: AbortSignal | undefined;

beforeEach(() => {
  vi.clearAllMocks();
  useAssistantStore.setState({ draft: NO_DRAFT, live: null, problem: null });
  vi.mocked(startConversation).mockResolvedValue(makeConversation());
  vi.mocked(askQuestion).mockImplementation((_, __, onEvent, given) => {
    say = onEvent;
    signal = given;
    return new Promise((resolve, reject) => {
      finish = resolve;
      fail = reject;
    });
  });
});

test("words show as they arrive, then the parts take their place", async () => {
  const asking = store().ask(question, C);
  expect(store().live).toMatchObject({ conversationId: C, question: question.text, words: "" });
  await vi.waitFor(() => expect(askQuestion).toHaveBeenCalled());
  expect(vi.mocked(askQuestion).mock.calls[0]!.slice(0, 2)).toEqual([
    C,
    { text: question.text, table_ids: [rates.id] },
  ]);
  say({ type: "trace", text: "Looked in Exchange rates" });
  say({ type: "token", text: "The shilling " });
  say({ type: "token", text: "is steady." });
  expect(store().live).toMatchObject({
    words: "The shilling is steady.",
    trace: ["Looked in Exchange rates"],
    answer: null,
  });
  say({ type: "part", part: answerParts[0] });
  say({ type: "part", part: answerParts[1] });
  expect(store().live!.answer).toBeNull(); // charts can't be read before the answer is saved
  say({ type: "end", message_id: uuid(502) });
  finish();
  await asking;
  expect(store().live!.answer).toEqual({ id: uuid(502), parts: answerParts.slice(0, 2) });
});

test("a first question starts a conversation", async () => {
  const onStart = vi.fn();
  const asking = store().ask(question, null, onStart);
  await vi.waitFor(() => expect(onStart).toHaveBeenCalledWith(C));
  expect(store().live!.conversationId).toBe(C);
  finish();
  await asking;
});

test("asking empties the box, and a refusal gives the question back", async () => {
  store().setDraft(question);
  const asking = store().ask(question, C);
  expect(store().draft).toEqual(NO_DRAFT);
  await vi.waitFor(() => expect(askQuestion).toHaveBeenCalled());
  const refusal = new ApiError(429, "too_many_questions", "Too many questions.");
  fail(refusal);
  await asking;
  expect(store()).toMatchObject({ live: null, problem: refusal, draft: question });
});

test("a refusal doesn't replace what was typed since", async () => {
  const asking = store().ask(question, C);
  const next = { text: "And the euro?", tables: [] };
  store().setDraft(next);
  await vi.waitFor(() => expect(askQuestion).toHaveBeenCalled());
  fail(new ApiError(0, "unreachable", "Fumbo can't be reached."));
  await asking;
  expect(store().draft).toEqual(next);
});

test("an answer that was cut off leaves its question where it was asked", async () => {
  const asking = store().ask(question, C);
  await vi.waitFor(() => expect(askQuestion).toHaveBeenCalled());
  say({ type: "token", text: "The shil" });
  fail(new ApiError(0, "cut_off", "The answer was cut off."));
  await asking;
  expect(store()).toMatchObject({ live: null, draft: NO_DRAFT });
  expect(store().problem?.code).toBe("cut_off");
});

test("an answer can be stopped", async () => {
  const asking = store().ask(question, C);
  await vi.waitFor(() => expect(askQuestion).toHaveBeenCalled());
  store().stop();
  expect(signal!.aborted).toBe(true);
  fail(new DOMException("Stopped", "AbortError"));
  await asking;
  expect(store()).toMatchObject({ live: null, problem: null, draft: NO_DRAFT });
});

test("a second question waits for the first one's answer", async () => {
  const asking = store().ask(question, C);
  await vi.waitFor(() => expect(askQuestion).toHaveBeenCalled());
  await store().ask({ text: "And now?", tables: [] }, C);
  expect(askQuestion).toHaveBeenCalledTimes(1);
  finish();
  await asking;
});
