import { z } from "zod";
import { tableRef } from "./catalogue";
import { id, moment } from "./common";
import { chartSpec, tableSpec } from "./widgets";

// --- What an answer is made of ---------------------------------------------------------------

const part = {
  /** Its place in the message, which stays the same when others are hidden. */
  index: z.number().int().min(0),
  /** The tables it draws on. */
  tables: z.array(tableRef),
};

export const textPart = z.object({ ...part, kind: z.literal("text"), text: z.string() });
export const chartPart = z.object({
  ...part,
  kind: z.literal("chart"),
  title: z.string(),
  spec: chartSpec,
});
export const tablePart = z.object({
  ...part,
  kind: z.literal("table"),
  title: z.string(),
  spec: tableSpec,
});
export const noticePart = z.object({ ...part, kind: z.literal("notice"), text: z.string() });

/** Questions to ask next. */
export const followUpsPart = z.object({
  ...part,
  kind: z.literal("follow_ups"),
  questions: z.array(z.string()),
});

/** What Fumbo looked at, a line at a time. */
export const tracePart = z.object({
  ...part,
  kind: z.literal("trace"),
  lines: z.array(z.string()),
});

export const facts = z.object({
  title: z.string().nullish(),
  items: z
    .array(z.object({ label: z.string(), value: z.string(), detail: z.string().default("") }))
    .min(1),
});
export const callout = z.object({ text: z.string().min(1), tone: z.enum(["info", "warning"]) });

export type Facts = z.infer<typeof facts>;
export type Callout = z.infer<typeof callout>;
export type ChartPart = z.infer<typeof chartPart>;
export type TablePart = z.infer<typeof tablePart>;

// --- Conversations ---------------------------------------------------------------------------

export const conversationSummary = z.object({ id, title: z.string(), updated_at: moment });

export const conversationList = z.object({ conversations: z.array(conversationSummary) });

/** A question or an answer. Each part is checked when it's shown, so one can't hide the rest. */
export const message = z.object({
  id,
  role: z.enum(["user", "assistant"]),
  parts: z.array(z.unknown()),
  has_hidden_parts: z.boolean(),
  created_at: moment,
});

export const conversation = conversationSummary.extend({ messages: z.array(message) });

/** Where a part of an answer was pinned. */
export const pinned = z.object({ dashboard_id: id, widget_id: id });

/** What arrives while an answer is being made. */
export const answerEvent = z.discriminatedUnion("type", [
  z.object({ type: z.literal("token"), text: z.string() }),
  z.object({ type: z.literal("trace"), text: z.string() }),
  z.object({ type: z.literal("part"), part: z.unknown() }),
]);
export const answerEnd = z.object({ message_id: id });

export type ConversationSummary = z.infer<typeof conversationSummary>;
export type Conversation = z.infer<typeof conversation>;
export type Message = z.infer<typeof message>;
export type Pinned = z.infer<typeof pinned>;
export type AnswerEvent = z.infer<typeof answerEvent> | { type: "end"; message_id: string };
export type NewQuestion = { text: string; table_ids: string[] };
