import { expect, test } from "@playwright/test";
import { choose, signIn, signInByHand, SUPERUSER } from "./support";

const NEW_PASSWORD = "a-password-of-their-own";

test("a new person chooses their own password, until it's reset", async ({ page, browser }) => {
  await signIn(page, SUPERUSER);
  await page.goto("/users");
  await page.getByRole("button", { name: "Add user" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Full name").fill("Faith Chebet");
  await dialog.getByLabel("Email").fill("faith.chebet@example.com");
  await choose(dialog, /^Explorer/);
  await dialog.getByRole("button", { name: "Add user" }).click();
  await expect(dialog.getByText("Faith Chebet is added")).toBeVisible();
  const temporary = await dialog.locator("code").innerText();
  await dialog.getByRole("button", { name: "Done" }).click();

  const context = await browser.newContext();
  const theirs = await context.newPage();
  await signInByHand(theirs, "faith.chebet@example.com", temporary);
  await expect(theirs).toHaveURL(/\/change-password$/);
  await theirs.goto("/visualize");
  await expect(theirs).toHaveURL(/\/change-password$/);
  await theirs.getByLabel(/temporary password/i).fill(temporary);
  await theirs.getByLabel("New password").fill(NEW_PASSWORD);
  await theirs.getByLabel("Type it again").fill(NEW_PASSWORD);
  await theirs.getByRole("button", { name: "Save and continue" }).click();
  await expect(theirs.getByRole("heading", { level: 1, name: /Faith/ })).toBeVisible();

  const row = page.getByRole("row", { name: /Faith Chebet/ });
  await row.getByRole("button", { name: "Reset password" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Reset password" }).click();
  await expect(page.getByRole("dialog").locator("code")).toBeVisible();

  await theirs.reload();
  await expect(theirs).toHaveURL(/\/login$/);
  await signInByHand(theirs, "faith.chebet@example.com", NEW_PASSWORD);
  await expect(theirs.getByText("That email and password don't match.")).toBeVisible();
  await context.close();
});

test("people make their own account only while sign-up is open", async ({ page, browser }) => {
  const context = await browser.newContext();
  const visitor = await context.newPage();
  await visitor.goto("/signup");
  await expect(visitor.getByLabel("Work email")).toHaveCount(0);

  await signIn(page, SUPERUSER);
  await page.goto("/settings");
  await page.getByRole("switch", { name: "Let people create their own accounts" }).click();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Settings saved.")).toBeVisible();

  await visitor.goto("/signup");
  await visitor.getByLabel("Full name").fill("George Mutua");
  await visitor.getByLabel("Work email").fill("george.mutua@example.com");
  await visitor.getByLabel("Password").fill(NEW_PASSWORD);
  await visitor.getByRole("button", { name: "Create account" }).click();
  await expect(visitor.getByRole("heading", { level: 1, name: /George/ })).toBeVisible();
  await context.close();
});
