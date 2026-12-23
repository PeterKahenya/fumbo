import { expect, test } from "@playwright/test";
import { ADMIN, expectNoStoredNames, signIn, startOneOff } from "./support";

test.beforeEach(({ page }) => signIn(page, ADMIN));

test("a new table waits for an admin, and is filled once they approve", async ({ page }) => {
  await startOneOff(page, "Rainfall by county");
  const run = page.url();
  await page.getByRole("link", { name: "Review 1 change" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Rainfall by county wants to make 1 change",
  );
  await expect(page.getByText("Nothing stored holds rainfall yet.")).toBeVisible();
  await expect(page.getByText("Rain in mm")).toBeVisible();
  await expect(page.locator("body")).not.toContainText("rain_mm");
  await page.getByRole("button", { name: "Approve change" }).click();
  await page.getByRole("link", { name: "Watch the run" }).click();

  await expect(page).toHaveURL(run);
  await expect(page.getByText("What changed, table by table")).toBeVisible();
  await page.goto("/visualize");
  await page
    .getByRole("link", { name: /Rainfall/ })
    .first()
    .click();
  await page.getByRole("tab", { name: "Rows" }).click();
  await expect(page.getByRole("grid", { name: "Rainfall" })).toContainText("Kisumu");
  await expectNoStoredNames(page);
});

test("feedback turns a change down, and stays in the run's log", async ({ page }) => {
  await startOneOff(page, "Livestock by county");
  await page.getByRole("link", { name: "Review 1 change" }).click();
  await page.getByRole("button", { name: "Give feedback" }).click();
  await page.getByLabel(/Tell Fumbo what to do instead/).fill("Leave the livestock out.");
  await page.getByRole("button", { name: "Send feedback" }).click();
  await page.getByRole("link", { name: "Watch the run" }).click();

  await expect(page.getByText("I left the counts out, as you asked.").first()).toBeVisible();
  await expect(page.getByText("Leave the livestock out.").first()).toBeVisible();
  await page.goto("/visualize");
  await expect(page.getByRole("link", { name: /Exchange rates/ }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: /Livestock/ })).toHaveCount(0);
});
