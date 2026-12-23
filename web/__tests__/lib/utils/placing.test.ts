import { expect, test } from "vitest";
import { nudge } from "@/lib/utils/placing";

const wide = { id: "wide", x: 0, y: 0, w: 12, h: 2 };
const left = { id: "left", x: 0, y: 2, w: 6, h: 4 };
const right = { id: "right", x: 6, y: 2, w: 6, h: 4 };
const below = { id: "below", x: 0, y: 6, w: 12, h: 3 };
const all = [wide, left, right, below];

test("a widget moves sideways only as far as the edge", () => {
  const narrow = { ...left, w: 3 };
  expect(nudge([narrow], "left", "ArrowRight", false)).toEqual([{ ...narrow, x: 1, y: 0 }]);
  expect(nudge([{ ...narrow, y: 0 }], "left", "ArrowLeft", false)).toEqual([]);
});

test("down changes places with what is below, and up changes them back", () => {
  const down = nudge([wide, below], "wide", "ArrowDown", false)!;
  expect(down).toEqual([
    { ...wide, y: 3 },
    { ...below, y: 0 },
  ]);
  expect(nudge(down, "wide", "ArrowUp", false)).toEqual([
    { ...wide, y: 0 },
    { ...below, y: 2 },
  ]);
});

test("the last widget can't go further down, nor the first further up", () => {
  expect(nudge(all, "below", "ArrowDown", false)).toEqual([]);
  expect(nudge(all, "wide", "ArrowUp", false)).toEqual([]);
});

test("one that grows pushes along what is below it", () => {
  expect(nudge(all, "left", "ArrowDown", true)).toEqual([
    { ...left, h: 5 },
    { ...below, y: 7 },
  ]);
});

test("one that shrinks keeps the least size", () => {
  expect(nudge([wide], "wide", "ArrowUp", true)).toEqual([]);
  expect(nudge([{ ...wide, w: 2 }], "wide", "ArrowLeft", true)).toEqual([]);
});

test("other keys do nothing", () => {
  expect(nudge(all, "left", "Enter", false)).toBeNull();
});
