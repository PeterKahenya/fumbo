import { expect, test } from "@playwright/test";
import { expectNoStoredNames, expectPlainText, EXPLORER, signIn } from "./support";

test("an answer's chart is pinned to a dashboard", async ({ page }) => {
  await signIn(page, EXPLORER);
  await page.goto("/interact");
  const box = page.getByRole("textbox", { name: "Ask a question about the data" });
  await box.fill("How has the shilling moved against the dollar?");
  await box.press("Enter");

  await expect(page).toHaveURL(/\/interact\/.+/);
  await expect(page.getByText("Looked in Exchange rates")).toBeVisible();
  await expect(page.getByText("Shillings per US dollar")).toBeVisible();
  await expect(page.getByRole("group", { name: "In December" })).toContainText("130.09");
  await expectNoStoredNames(page);
  await expectPlainText(page);

  await page.getByRole("button", { name: "Pin to dashboard" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Pin", exact: true }).click();
  await expect(page.getByText("Pinned to My dashboard.")).toBeVisible();
  await page.goto("/dashboards");
  await page.getByRole("link", { name: /My dashboard/ }).click();
  await expect(page.getByRole("heading", { name: "Shillings per US dollar" })).toBeVisible();

  await page.goto("/interact");
  await page
    .getByRole("navigation", { name: "Conversations" })
    .getByRole("link", { name: /against the dollar/ })
    .click();
  await expect(page.getByText("Shillings per US dollar")).toBeVisible();
});

test("a question about a hidden table is told that Fumbo can't see it", async ({ page }) => {
  await signIn(page, EXPLORER);
  await page.goto("/interact");
  const box = page.getByRole("textbox", { name: "Ask a question about the data" });
  await box.fill("Who holds the domestic debt?");
  await box.press("Enter");
  await expect(page.getByText(/I can't see any data about that/)).toBeVisible();
  await expect(page.getByText(/Pension funds|Commercial banks/)).toHaveCount(0);
});
