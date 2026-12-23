import { expect, test } from "@playwright/test";
import { ADMIN, expectNoStoredNames, expectPlainText, EXPLORER, send, signIn } from "./support";

test("an explorer finds a table, pages through it and sees where a value came from", async ({
  page,
}) => {
  await signIn(page, EXPLORER);
  await page.goto("/visualize");
  await page.getByLabel("Search data tables").fill("exchange");
  await page
    .getByRole("link", { name: /Exchange rates/ })
    .first()
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Exchange rates" })).toBeVisible();
  await expect(page.getByText("KES per unit by currency")).toBeVisible();
  await expect(page.getByRole("tab", { name: "History" })).toHaveCount(0);

  await page.getByRole("tab", { name: "Rows" }).click();
  await expect(page.getByText(/^Rows 1–\d+ of \d+, newest first$/)).toBeVisible();
  await page.getByRole("button", { name: "Next page" }).click();
  await expect(page.getByText(/^Rows 1–/)).toHaveCount(0);

  await page.getByRole("grid", { name: "Exchange rates" }).locator("[data-cell]").first().click();
  const source = page.getByRole("dialog", { name: "Where this value came from" });
  await expect(source).toContainText("CBK weekly bulletin");
  await expectNoStoredNames(page);
  await expectPlainText(page);
});

test("a table that is hidden from someone isn't there for them", async ({ page, browser }) => {
  await signIn(page, ADMIN);
  const { tables } = await (await send(page, "GET", "/catalogue")).json();
  const hidden = tables.find(({ title }: { title: string }) => title === "Domestic debt");

  const context = await browser.newContext();
  const theirs = await context.newPage();
  await signIn(theirs, EXPLORER);
  await theirs.goto("/visualize");
  await expect(theirs.getByRole("link", { name: /Exchange rates/ }).first()).toBeVisible();
  await expect(theirs.getByText("Domestic debt")).toHaveCount(0);
  await theirs.goto(`/visualize/${hidden.id}`);
  await expect(theirs.getByRole("alert").filter({ hasText: /\w/ })).toBeVisible();
  await expect(theirs.getByText("Domestic debt")).toHaveCount(0);
  await context.close();
});
