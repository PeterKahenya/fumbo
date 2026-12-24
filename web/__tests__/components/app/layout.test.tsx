import { cookies } from "next/headers";
import type { ReactElement } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import RootLayout, { generateViewport } from "@/app/layout";

vi.mock("next/headers");
vi.mock("next/server", () => ({ connection: async () => {} }));
// Next.js builds these in; a test has no use for the files.
vi.mock("geist/font/mono", () => ({ GeistMono: { variable: "mono" } }));
vi.mock("geist/font/sans", () => ({ GeistSans: { variable: "sans" } }));

function keep(theme: string | undefined): void {
  vi.mocked(cookies).mockResolvedValue({
    get: (name: string) => (name === "fumbo_theme" && theme ? { name, value: theme } : undefined),
  } as Awaited<ReturnType<typeof cookies>>);
}

async function servedTheme(): Promise<string> {
  const html = (await RootLayout({ children: null })) as ReactElement<{ "data-theme": string }>;
  return html.props["data-theme"];
}

beforeEach(() => vi.resetAllMocks());

test("a first visit is served dark", async () => {
  keep(undefined);
  expect(await servedTheme()).toBe("dark");
  expect(await generateViewport()).toEqual({ colorScheme: "dark" });
});

test("someone who chose light is served light, so nothing flashes dark first", async () => {
  keep("light");
  expect(await servedTheme()).toBe("light");
  expect(await generateViewport()).toEqual({ colorScheme: "light" });
});
