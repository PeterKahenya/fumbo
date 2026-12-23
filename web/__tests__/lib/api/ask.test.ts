import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import { askQuestion } from "@/lib/api/conversations";
import type { AnswerEvent } from "@/lib/types/conversations";
import { goTo } from "@/lib/utils/navigate";
import { answerParts, uuid } from "../../fixtures";

vi.mock("@/lib/utils/navigate");

const fetched = vi.fn<typeof fetch>();
const question = { text: "How is the shilling?", table_ids: [uuid(200)] };

beforeEach(() => vi.stubGlobal("fetch", fetched));
afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

/** Answer with these bytes, a few at a time. */
function stream(text: string, size = 7): Response {
  const bytes = new TextEncoder().encode(text);
  return new Response(
    new ReadableStream<Uint8Array>({
      start(controller) {
        for (let at = 0; at < bytes.length; at += size) {
          controller.enqueue(bytes.slice(at, at + size));
        }
        controller.close();
      },
    }),
    { headers: { "content-type": "text/event-stream" } },
  );
}

async function ask(): Promise<AnswerEvent[]> {
  const events: AnswerEvent[] = [];
  await askQuestion(uuid(500), question, (event) => events.push(event));
  return events;
}

test("an answer is read as it arrives", async () => {
  fetched.mockResolvedValue(
    stream(
      [
        `data: {"type":"trace","text":"Looked in Exchange rates"}`,
        `data: {"type":"token","text":"Steady — “very”"}`,
        `: beat`,
        `data: ${JSON.stringify({ type: "part", part: answerParts[0] })}`,
        `event: end\ndata: {"message_id":"${uuid(502)}"}`,
        "",
      ].join("\n\n"),
    ),
  );
  expect(await ask()).toEqual([
    { type: "trace", text: "Looked in Exchange rates" },
    { type: "token", text: "Steady — “very”" },
    { type: "part", part: answerParts[0] },
    { type: "end", message_id: uuid(502) },
  ]);
  const [url, sent] = fetched.mock.calls[0]!;
  expect(url).toBe(`/api/conversations/${uuid(500)}/messages`);
  expect(sent).toMatchObject({ method: "POST", body: JSON.stringify(question) });
});

test("a refusal says why", async () => {
  const refusal = {
    code: "too_many_questions",
    message: "Too many questions. Try again in 4 min.",
  };
  fetched.mockResolvedValue(Response.json(refusal, { status: 429 }));
  await expect(ask()).rejects.toEqual(
    new ApiError(429, "too_many_questions", "Too many questions. Try again in 4 min."),
  );
});

test("someone whose session has ended is sent to sign in", async () => {
  const refusal = { code: "not_signed_in", message: "Sign in to continue." };
  fetched.mockResolvedValue(Response.json(refusal, { status: 401 }));
  await expect(ask()).rejects.toBeInstanceOf(ApiError);
  expect(goTo).toHaveBeenCalledWith("/login");
});

test("a service that can't be reached is said in words", async () => {
  fetched.mockRejectedValue(new TypeError("Failed to fetch"));
  await expect(ask()).rejects.toMatchObject({ code: "unreachable" });
});

test("an answer that stops half way is not taken for a whole one", async () => {
  fetched.mockResolvedValue(stream(`data: {"type":"token","text":"The shil"}\n\n`));
  await expect(ask()).rejects.toMatchObject({ code: "cut_off" });
});
