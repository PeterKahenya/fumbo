import { expect, test } from "@playwright/test";
import {
  ADMIN,
  expectNoStoredNames,
  expectPlainText,
  EXPLORER,
  signIn,
  startOneOff,
} from "./support";

test("an admin follows a run that is going from Home", async ({ page }) => {
  await signIn(page, ADMIN);
  await startOneOff(page, "A very long list to watch");
  const run = page.url();
  await page.goto("/");
  await page.getByRole("link", { name: "Watch live" }).click();
  await expect(page).toHaveURL(run);
  await page.getByRole("button", { name: "Cancel run" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Cancel run" }).click();
  await expect(page.getByText(/^Cancelled by/)).toBeVisible();
});

test("an explorer's Home and search say nothing of runs or hidden tables", async ({ page }) => {
  await signIn(page, EXPLORER);
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: /Daudi/ })).toBeVisible();
  await expect(page.getByRole("table", { name: "Recently updated tables" })).toBeVisible();
  await expect(page.getByText("Domestic debt")).toHaveCount(0);
  await expect(page.getByText("Activity")).toHaveCount(0);
  await expectNoStoredNames(page);
  await expectPlainText(page);

  const search = page.getByRole("combobox", { name: "Search" });
  await search.fill("debt");
  await expect(page.getByText("Nothing matches “debt”.")).toBeVisible();
  await search.fill("bulletin");
  await expect(page.getByText("Nothing matches “bulletin”.")).toBeVisible();
  await search.fill("exchange");
  await expect(page.getByRole("option", { name: /Exchange rates/ })).toBeVisible();
});
