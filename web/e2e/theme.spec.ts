import { expect, test } from "@playwright/test";
import { ADMIN, EXPLORER, GRANTED_EXPLORER, signIn, SUPERUSER } from "./support";

test("a chosen theme is kept, and the server draws the page in it", async ({ page }) => {
  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  const theme = page.locator("html");

  await page.emulateMedia({ colorScheme: "light" }); // which Fumbo doesn't follow
  await page.goto("/login");
  await expect(theme).toHaveAttribute("data-theme", "dark");
  await page.getByRole("button", { name: "Use light theme" }).click();
  await expect(theme).toHaveAttribute("data-theme", "light");

  // What the server sends, before any script has run: nothing can flash dark first.
  const served = await (await page.request.get("/login")).text();
  expect(served).toContain('data-theme="light"');

  await page.reload();
  await expect(theme).toHaveAttribute("data-theme", "light");
  await expect(page.getByRole("button", { name: "Use dark theme" })).toBeVisible();

  await signIn(page, EXPLORER);
  await page.goto("/");
  await page.getByRole("button", { name: "Use dark theme" }).click();
  await expect(theme).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(theme).toHaveAttribute("data-theme", "dark");

  expect(problems).toEqual([]);
});

test("a tick that can't be changed can still be read on a light page", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "fumbo_theme", value: "light", url: baseURL! }]);
  await signIn(page, ADMIN);
  await page.goto("/access");
  // A table that everyone sees is ticked for each explorer, and locked.
  const locked = page.locator('input[type="checkbox"]:checked:disabled').first();
  await expect(locked).toHaveCSS("opacity", "1");
  await expect(locked).toHaveCSS("appearance", "none");
});

test("a name still fits beside the sidebar's two buttons", async ({ page }) => {
  await signIn(page, GRANTED_EXPLORER);
  await page.goto("/");
  const name = page.getByRole("navigation", { name: "Main" }).getByText("Cynthia Mwangi");
  await expect(name).toBeVisible();
  expect(await name.evaluate((element) => element.scrollWidth - element.clientWidth)).toBe(0);
});

test("the browser's bar keeps the chosen colour from page to page", async ({ page }) => {
  await signIn(page, EXPLORER);
  await page.goto("/");
  await page.getByRole("button", { name: "Use light theme" }).click();
  const bar = page.locator('meta[name="theme-color"]');
  await expect(bar).toHaveAttribute("content", "#F4F4F4");

  await page.getByRole("link", { name: "Data tables", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Data tables" })).toBeVisible();
  await expect(bar).toHaveCount(1);
  await expect(bar).toHaveAttribute("content", "#F4F4F4");
});

test("in a contrast theme the locked tick is left to the browser", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "fumbo_theme", value: "light", url: baseURL! }]);
  await page.emulateMedia({ forcedColors: "active", colorScheme: "light" });
  await signIn(page, ADMIN);
  await page.goto("/access");
  // Forced colours drop backgrounds, so a box drawn with one would be empty.
  const locked = page.locator('input[type="checkbox"]:checked:disabled').first();
  await expect(locked).toHaveCSS("appearance", "auto");
});

test("a button on a white card darkens under the pointer", async ({ page, baseURL }) => {
  await page.context().addCookies([{ name: "fumbo_theme", value: "light", url: baseURL! }]);
  await signIn(page, SUPERUSER);
  await page.goto("/users");
  await page.getByRole("button", { name: "Add user" }).click();
  const close = page.getByRole("dialog").getByRole("button", { name: "Close" });
  await close.hover();
  await expect(close).toHaveCSS("background-color", "rgb(238, 238, 238)");
});
