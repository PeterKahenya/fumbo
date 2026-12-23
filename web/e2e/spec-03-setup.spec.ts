import { expect, test } from "@playwright/test";
import { PASSWORD, send, signIn, signInByHand, SUPERUSER } from "./support";

test("the first admin sets Fumbo up once, and explorers are never asked to", async ({
  page,
  browser,
}) => {
  await signInByHand(page, SUPERUSER);
  await expect(page).toHaveURL(/\/setup$/);
  await expect(page.getByRole("heading", { name: "Let's get Fumbo ready" })).toBeVisible();

  const explorer = { name: "Esther Naliaka", email: "esther.naliaka@example.com" };
  const added = await send(page, "POST", "/users", { ...explorer, role: "explorer" });
  const { temporary_password } = await added.json();
  const theirs = await browser.newPage();
  await signInByHand(theirs, explorer.email, temporary_password);
  await expect(theirs).toHaveURL(/\/change-password$/);
  await theirs.goto("/setup");
  await expect(theirs).not.toHaveURL(/\/setup$/);
  await theirs.close();

  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByRole("button", { name: "Skip and finish" }).click();
  await expect(page.getByRole("heading", { name: "Fumbo is set up" })).toBeVisible();
  await page.getByRole("button", { name: "Go to Fumbo" }).click();
  await expect(page.getByRole("heading", { level: 1, name: /^Good / })).toBeVisible();

  await signIn(page, SUPERUSER, PASSWORD);
  await page.goto("/setup");
  await expect(page).toHaveURL(/\/$/);
});
