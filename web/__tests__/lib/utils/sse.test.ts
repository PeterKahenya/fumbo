import { expect, test } from "vitest";
import { sseParser, type ServerEvent } from "@/lib/utils/sse";

function read(...chunks: string[]): ServerEvent[] {
  const events: ServerEvent[] = [];
  const feed = sseParser((event) => events.push(event));
  chunks.forEach(feed);
  return events;
}

const hello = { name: "message", data: "hello" };

test("events that come whole are read", () => {
  expect(read('data: {"a":1}\n\nevent: end\ndata: {}\n\n')).toEqual([
    { name: "message", data: '{"a":1}' },
    { name: "end", data: "{}" },
  ]);
});

test("events split anywhere are put together again", () => {
  const whole = "event: end\ndata: hello\n\n";
  for (let at = 1; at < whole.length; at += 1) {
    expect(read(whole.slice(0, at), whole.slice(at))).toEqual([{ name: "end", data: "hello" }]);
  }
});

test("data over several lines keeps its line breaks", () => {
  expect(read("data: one\ndata: two\n\n")).toEqual([{ name: "message", data: "one\ntwo" }]);
});

test("the comments that keep a connection open are left out", () => {
  expect(read(": beat\n\n", "data: hello\n\n", ": beat\n\n")).toEqual([hello]);
});

test("lines may end as they do on Windows, even split in two", () => {
  expect(read("data: hello\r", "\n\r\n")).toEqual([hello]);
});

test("an event that never ends isn't given", () => {
  expect(read("data: hello\n")).toEqual([]);
});
