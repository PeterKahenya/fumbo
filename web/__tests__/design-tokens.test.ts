import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { parse } from "yaml";

type Typography = Record<string, string | number>;
type Tokens = {
  colors: Record<string, string>;
  "colors-light": Record<string, string>;
  typography: Record<string, Typography>;
  rounded: Record<string, string>;
  spacing: Record<string, string>;
};

const css = readFileSync(resolve(__dirname, "../app/globals.css"), "utf8");
const design = readFileSync(resolve(__dirname, "../../DESIGN.md"), "utf8");
const tokens = parse(design.split(/^---$/m)[1] ?? "") as Tokens;
/** The block that replaces the colours of `@theme` while the light theme is on. */
const light = /^:root\[data-theme="light"\] \{$([\s\S]*?)^\}/m.exec(css)?.[1] ?? "";

function valueOf(name: string, within = css): string | undefined {
  return new RegExp(`^\\s*--${name}:\\s*([^;]+);`, "m").exec(within)?.[1]?.toLowerCase();
}

describe("the theme has the same values as DESIGN.md", () => {
  it.each(Object.entries(tokens.colors))("colour %s", (name, value) => {
    expect(valueOf(`color-${name}`)).toBe(value.toLowerCase());
  });

  it.each(Object.entries(tokens["colors-light"]))("light colour %s", (name, value) => {
    expect(valueOf(`color-${name}`, light)).toBe(value.toLowerCase());
  });

  it("the light theme has every colour the dark one has", () => {
    expect(Object.keys(tokens["colors-light"])).toEqual(Object.keys(tokens.colors));
  });

  it.each(Object.entries(tokens.rounded))("radius %s", (name, value) => {
    expect(valueOf(`radius-${name}`)).toBe(value);
  });

  it.each(Object.entries(tokens.spacing))("spacing %s", (name, value) => {
    expect(valueOf(`spacing-${name}`)).toBe(value);
  });

  it.each(Object.entries(tokens.typography))("type %s", (name, type) => {
    expect(valueOf(`text-${name}`)).toBe(type.fontSize);
    expect(valueOf(`text-${name}--line-height`)).toBe(String(type.lineHeight));
    expect(valueOf(`text-${name}--font-weight`)).toBe(String(type.fontWeight));
    expect(valueOf(`text-${name}--letter-spacing`)).toBe(type.letterSpacing);
  });
});

/** How far apart two opaque colours are, as WCAG measures it. */
function contrast(one: string, other: string): number {
  const [high, low] = [one, other]
    .map((colour) => {
      const [red = 0, green = 0, blue = 0] = [1, 3, 5].map((at) => {
        const part = parseInt(colour.slice(at, at + 2), 16) / 255;
        return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
    })
    .sort((a, b) => b - a) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

describe.each([
  ["dark", tokens.colors],
  ["light", tokens["colors-light"]],
])("the %s theme can be read", (_, colours) => {
  const on = (ink: string, ground: string) => contrast(colours[ink]!, colours[ground]!);
  const GROUNDS = ["surface", "surface-panel", "surface-inset", "surface-card"];
  const MARKS = [
    ...["1", "2", "3", "4", "5", "6", "7", "8"].map((step) => `series-${step}`),
    ...["1", "2", "3", "4", "5"].map((step) => `ramp-${step}`),
    ...["accent", "good", "warning", "serious", "critical"],
  ];

  it.each(["on-surface", "on-surface-muted", "on-surface-subtle"])("text in %s", (ink) => {
    for (const ground of [...GROUNDS, "surface-row-hover", "surface-card-hover"]) {
      expect(on(ink, ground), ground).toBeGreaterThanOrEqual(4.5);
    }
  });

  it.each(["up", "down", "good", "warning", "serious", "critical-text"])(
    "words in %s on a card",
    (ink) => expect(on(ink, "surface-card")).toBeGreaterThanOrEqual(4.5),
  );

  it.each([
    ["on-primary", "primary"],
    ["on-accent", "accent"],
    ["on-warning", "warning"],
    ["on-critical", "critical-strong"],
  ])("a label in %s on %s", (ink, fill) => expect(on(ink, fill)).toBeGreaterThanOrEqual(4.5));

  it.each(MARKS)("a chart or status mark in %s on a card", (mark) => {
    expect(on(mark, "surface-card")).toBeGreaterThanOrEqual(3);
  });

  it.each(["control-border", "control-off"])("the edge of a control in %s", (edge) => {
    for (const ground of GROUNDS) expect(on(edge, ground), ground).toBeGreaterThanOrEqual(3);
  });
});
