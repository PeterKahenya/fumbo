import { expect, test } from "@playwright/test";
import { GRANTED_EXPLORER, signInByHand, SUPERUSER } from "./support";

test("a visitor signs in, sees what their role can do, and leaves nothing behind", async ({
  page,
}) => {
  await page.goto("/tasks");
  await expect(page).toHaveURL(/\/login$/);

  await signInByHand(page, SUPERUSER, "not-the-password");
  await expect(page.getByRole("alert").filter({ hasText: "don't match" })).toBeVisible();

  await signInByHand(page, SUPERUSER);
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Users" })).toBeVisible();
  await expect(menu.getByRole("link", { name: "Tasks" })).toBeVisible();

  await page.goto("/tasks");
  await page.getByRole("link", { name: "CBK weekly bulletin" }).click();
  await expect(page.getByRole("button", { name: "Run now" })).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByText("CBK weekly bulletin")).toHaveCount(0);
});

test("an explorer isn't offered admin pages, and can't open them", async ({ page }) => {
  await signInByHand(page, GRANTED_EXPLORER);
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link", { name: "Data tables" })).toBeVisible();
  await expect(menu.getByRole("link", { name: "Tasks" })).toHaveCount(0);

  for (const address of ["/runs", "/tasks", "/approvals", "/access", "/settings", "/users"]) {
    await page.goto(address);
    await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();
  }
});

test("the page answers its probe, and only runs its own scripts", async ({ page, request }) => {
  expect((await request.get("/healthz")).status()).toBe(200);

  const problems: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(message.text());
  });
  const response = await page.goto("/login");
  const policy = response?.headers()["content-security-policy"] ?? "";
  expect(policy).toContain("default-src 'self'");
  expect(policy).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic';/);
  await expect(page.getByRole("button", { name: "Sign in" })).toBeEnabled();
  expect(problems).toEqual([]);
});
