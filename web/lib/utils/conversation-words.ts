import type { ConversationSummary } from "@/lib/types/conversations";
import { daysAgo } from "./format";

const WEEK_DAYS = 7;

export type ConversationGroup = { label: string; conversations: ConversationSummary[] };

/** Sort conversations into today's, this week's and earlier ones. */
export function groupByAge(
  conversations: readonly ConversationSummary[],
  now: Date = new Date(),
): ConversationGroup[] {
  const between = (from: number, to: number) =>
    conversations.filter(({ updated_at }) => {
      const days = daysAgo(updated_at, now);
      return days >= from && days < to;
    });
  return [
    { label: "Today", conversations: between(-Infinity, 1) },
    { label: "This week", conversations: between(1, WEEK_DAYS) },
    { label: "Earlier", conversations: between(WEEK_DAYS, Infinity) },
  ].filter((group) => group.conversations.length);
}
