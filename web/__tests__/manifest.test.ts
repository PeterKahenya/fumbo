import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import manifest from "@/app/manifest";

it("the manifest has the brand's colours and icons that exist", () => {
  const { background_color, theme_color, icons = [] } = manifest();

  expect([background_color, theme_color]).toEqual(["#0B0B0B", "#0B0B0B"]);
  expect(icons.map((icon) => [icon.src, icon.purpose])).toEqual([
    ["/icon-192.png", undefined],
    ["/icon-512.png", undefined],
    ["/icon-maskable-512.png", "maskable"],
  ]);
  for (const icon of icons) {
    expect(existsSync(resolve(__dirname, `../public${icon.src}`))).toBe(true);
  }
});
