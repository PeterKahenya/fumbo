import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, test } from "vitest";
import { widgetSpec } from "@/lib/types/widgets";

// The service checks the same examples, so both sides agree on what a widget is.
const examples = JSON.parse(
  readFileSync(resolve("../service/tests/fixtures/widget_specs.json"), "utf8"),
) as Record<"accepted" | "refused", Record<string, unknown>>;

test.each(Object.entries(examples.accepted))("%s is accepted", (_, spec) => {
  expect(widgetSpec.safeParse(spec).success).toBe(true);
});

test.each(Object.entries(examples.refused))("%s is refused", (_, spec) => {
  expect(widgetSpec.safeParse(spec).success).toBe(false);
});
