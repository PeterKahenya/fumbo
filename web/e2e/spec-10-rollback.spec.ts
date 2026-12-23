import { expect, test, type Page } from "@playwright/test";
import { ADMIN, signIn, startOneOff } from "./support";

async function rollBack(page: Page, run: string): Promise<void> {
  await page.goto(run);
  await page.getByRole("button", { name: "Roll back run" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "Roll back run" }).click();
  await expect(dialog).toHaveCount(0);
}

test("what a later run needs stays until that run is rolled back too", async ({ page }) => {
  await signIn(page, ADMIN);
  const runs: string[] = [];
  for (const name of ["Swedish krona", "Rates of the krona"]) {
    await startOneOff(page, name);
    await expect(page.getByText("What changed, table by table")).toBeVisible();
    runs.push(page.url());
  }
  const [currency, rates] = runs as [string, string];

  await page.goto(currency);
  await page.getByRole("button", { name: "Roll back run" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("because a later run needs it");
  await expect(dialog.getByRole("link", { name: /Rates of the krona/ })).toBeVisible();
  await dialog.getByRole("button", { name: "Keep the data" }).click();

  await rollBack(page, rates);
  await expect(page.getByText(/^Rolled back by Brian Otieno/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Roll back run" })).toHaveCount(0);
  await rollBack(page, currency);
  await expect(page.getByText(/^Rolled back by Brian Otieno/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Roll back run" })).toHaveCount(0);

  await page.goto("/runs");
  await expect(page.getByRole("row", { name: /Swedish krona/ })).toContainText("Rolled back");
});
