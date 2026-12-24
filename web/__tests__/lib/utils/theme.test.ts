import { afterEach, expect, test, vi } from "vitest";
import { keepTheme, THEME_COOKIE, themeOf } from "@/lib/utils/theme";

afterEach(() => {
  delete document.documentElement.dataset.theme;
  document.cookie = `${THEME_COOKIE}=; Max-Age=0; Path=/`;
  vi.restoreAllMocks();
});

test.each([
  [undefined, "dark"],
  ["dark", "dark"],
  ["light", "light"],
  ["sepia", "dark"],
] as const)("a kept value of %s shows the %s theme", (kept, theme) => {
  expect(themeOf(kept)).toBe(theme);
});

test("choosing a theme changes the page at once", () => {
  keepTheme("light");
  expect(document.documentElement.dataset.theme).toBe("light");
});

test("the choice is kept for a year, for every page of this site only", () => {
  const written = vi.spyOn(document, "cookie", "set");
  keepTheme("light");
  expect(written).toHaveBeenCalledWith(
    "fumbo_theme=light; Path=/; Max-Age=31536000; SameSite=Lax",
  );
});
