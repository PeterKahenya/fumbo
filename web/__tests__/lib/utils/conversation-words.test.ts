import { expect, test } from "vitest";
import { groupByAge } from "@/lib/utils/conversation-words";
import { uuid } from "../../fixtures";

const now = new Date("2026-12-18T09:00:00Z");
const from = (n: number, updated_at: string) => ({
  id: uuid(n),
  title: `Question ${n}`,
  updated_at,
});

test("conversations are grouped by when they were last used", () => {
  const today = from(1, "2026-12-17T21:30:00Z"); // after midnight in Nairobi
  const yesterday = from(2, "2026-12-17T20:00:00Z");
  const lastFriday = from(3, "2026-12-11T09:00:00Z");
  expect(groupByAge([today, yesterday, lastFriday], now)).toEqual([
    { label: "Today", conversations: [today] },
    { label: "This week", conversations: [yesterday] },
    { label: "Earlier", conversations: [lastFriday] },
  ]);
});

test("groups with nothing in them are left out", () => {
  expect(groupByAge([], now)).toEqual([]);
});
