import { expect, test } from "vitest";
import { mentionAt, namedIn, withMention } from "@/lib/utils/mentions";
import { uuid } from "../../fixtures";

const rates = { id: uuid(200), title: "Exchange rates" };
const bills = { id: uuid(210), title: "Treasury bill auctions" };

test.each([
  ["@", 1, { start: 0, words: "" }],
  ["How is @exch", 12, { start: 7, words: "exch" }],
  ["How is @exchange ra", 19, { start: 7, words: "exchange ra" }],
  ["How is @exch doing", 12, { start: 7, words: "exch" }],
])("a table is being named in %j at %i", (text, caret, expected) => {
  expect(mentionAt(text, caret)).toEqual(expected);
});

test.each([
  ["no mention", 5],
  ["amina@example.com", 17],
  ["@one\nnext line", 14],
])("no table is being named in %j at %i", (text, caret) => {
  expect(mentionAt(text, caret)).toBeNull();
});

test("choosing a table puts its name where it was being typed", () => {
  expect(withMention("How is @exch doing", 12, { start: 7, words: "exch" }, rates)).toEqual({
    text: "How is @Exchange rates doing",
    caret: 23,
  });
  expect(withMention("@", 1, { start: 0, words: "" }, bills)).toEqual({
    text: "@Treasury bill auctions ",
    caret: 24,
  });
});

test("only tables still named in the question go with it", () => {
  expect(namedIn("Compare @Exchange rates", [rates, bills])).toEqual([rates]);
  expect(namedIn("Compare Exchange rates", [rates])).toEqual([]);
});
