import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { parse } from "yaml";

type Typography = Record<string, string | number>;
type Tokens = {
  colors: Record<string, string>;
  typography: Record<string, Typography>;
  rounded: Record<string, string>;
  spacing: Record<string, string>;
};

const css = readFileSync(resolve(__dirname, "../app/globals.css"), "utf8");
const design = readFileSync(resolve(__dirname, "../../DESIGN.md"), "utf8");
const tokens = parse(design.split(/^---$/m)[1] ?? "") as Tokens;

function valueOf(name: string): string | undefined {
  return new RegExp(`^\\s*--${name}:\\s*([^;]+);`, "m").exec(css)?.[1]?.toLowerCase();
}

describe("the theme has the same values as DESIGN.md", () => {
  it.each(Object.entries(tokens.colors))("colour %s", (name, value) => {
    expect(valueOf(`color-${name}`)).toBe(value.toLowerCase());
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
